"""Application/API boundary between the Desktop UI and the Python trading engine.

Stage 2 integrates genuine read-only operational telemetry from:
- `OperationalFeedHealthMonitor` (authoritative tick, candle, persistence, reconciliation health)
- `SingleInstanceCollectorLock` (authoritative Windows process lock inspection)
- `logs/nifty_collector_status.jsonl` and `logs/nifty_monitoring_alerts.jsonl`
- `config/operator/desk_config.json` and `src.execution.gates`

Does not duplicate health calculations, open Kite/PostgreSQL connections, or mutate orders.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Protocol
from zoneinfo import ZoneInfo

from src.desk_ops.analytics import AnalyticsError, analyze_trades
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence, list_analysis_history
from src.desk_ops.ops_bars_reader import read_ops_completed_bars
from src.desk_ops.trade_decision_engine import run_trade_decision_cycle
from src.desk_ops.owner_inputs import OwnerInputError, load_desk_config_payload
from src.desk_ops.risk_profile import RiskProfileError, validate_profile_dict
from src.desktop_app.models import (
    AnalysisHistoryItem,
    DATA_SOURCE_LIVE,
    DATA_SOURCE_MOCK,
    DATA_SOURCE_READ_ONLY,
    DATA_SOURCE_UNAVAILABLE,
    DashboardSnapshot,
    DeskCommand,
    DeskCommandResult,
    JournalTradeRecord,
    CompletedBarItem,
    CompletedBarsSnapshot,
    NiftyIntelligenceSnapshot,
    OpenPositionSummary,
    OrderRecordView,
    PaperCandidateItem,
    PaperWorkspaceSnapshot,
    PerformanceSnapshot,
    PositionsOrdersSnapshot,
    RiskConfigSnapshot,
    SystemEventItem,
    TradeDecisionSnapshot,
    TradeDecisionView,
    TradeJournalSnapshot,
    CollectorTelemetryDetail,
    QualificationView,
    SweepHistoryEntry,
)
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    execution_mode,
    order_mutation_enabled,
)
from src.execution.ledger import BrokerOrderLedger
from src.integrations.kite.feed_health import (
    HEALTH_HEALTHY,
    HEALTH_UNKNOWN,
    STATE_RECONCILING,
    OperationalFeedHealthMonitor,
    describe_data_quality,
    describe_feed_status,
)
from src.integrations.kite.redact import redact_text
from src.settlement.display import annotate_bar_states
from src.desk_ops.settled_qualification import qualify_engine_decision
from src.settlement.pg import settlement_provider_from_env
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.monitoring.feed_admission import (
    FeedAdmissionGuard,
    FeedHealthAssessment,
    assessment_from_mapping,
    classify_feed_health,
    evidence_from_report,
)
from src.monitoring.lock import SingleInstanceCollectorLock
from src.operations.component_status import (
    COLLECTOR_RUNNING,
    OperationalStatus,
    derive_operational_status,
)
from src.operations.log_tail import read_tail_records
from src.operations.supervisor_state import read_state as read_supervisor_state
from src.options_paper.sqlite_repository import PaperJournalError, SqliteOptionsPaperRepository

# Bounded alert-log tail for the dashboard (the full log is never re-read per refresh).
ALERT_TAIL_RECORDS = 2000
ALERT_TAIL_BYTES = 1024 * 1024

IST = ZoneInfo("Asia/Kolkata")

_FORBIDDEN_ORDER_ACTIONS = frozenset(
    {
        "place_order",
        "modify_order",
        "cancel_order",
        "enable_real_execution",
        "submit_broker_order",
    }
)

_SWEEP_HISTORY_LIMIT = 10
_PLAN_FIELDS = ("label", "direction", "entry", "stop", "risk_points", "target", "sizing")


def qualification_view_from_payload(payload: Any) -> QualificationView | None:
    """Map an engine qualification payload to the read model; None when absent or malformed."""
    if not isinstance(payload, dict) or not isinstance(payload.get("outcome"), str):
        return None

    def _strs(value: Any) -> tuple[str, ...]:
        return tuple(str(x) for x in value) if isinstance(value, list) else ()

    plan = payload.get("plan")
    plan_rows = (
        tuple((name, str(plan.get(name))) for name in _PLAN_FIELDS if plan.get(name) is not None)
        if isinstance(plan, dict) else ()
    )
    c = payload.get("canonical")
    canonical = (
        f"{c.get('final_decision')}/{c.get('setup')} on canonical versions "
        f"({'agrees' if c.get('agrees') is True else 'DIFFERS'}; corrected inputs {c.get('corrected_inputs')})"
        if isinstance(c, dict) else ""
    )
    h = payload.get("historical_context")
    h = h if isinstance(h, dict) else {}
    ev = h.get("evidence") if isinstance(h.get("evidence"), list) else []
    first = ev[0] if ev and isinstance(ev[0], dict) else {}
    prov = first.get("provenance") if isinstance(first.get("provenance"), dict) else {}
    provenance = (
        f"{first.get('evidence_id')} v{first.get('version')} | dataset {first.get('dataset_id')} "
        f"[{first.get('dataset_partition')}] | source {prov.get('source_id')}"
        if first else ""
    )
    return QualificationView(
        outcome=payload["outcome"],
        engine_decision=str(payload.get("engine_decision") or ""),
        reasons=_strs(payload.get("reasons")),
        inputs=_strs(payload.get("inputs")),
        evidence=str(payload.get("evidence") or ""),
        plan=plan_rows,
        executable=False,
        canonical=canonical,
        historical_gate=str(h.get("gate") or "NOT_REPORTED"),
        historical_status=str(h.get("status") or "UNAVAILABLE"),
        historical_label=str(h.get("label") or "UNAVAILABLE"),
        historical_summary=str(h.get("summary") or ""),
        historical_provenance=provenance,
    )


def _count(value: Any) -> int | None:
    """Non-negative integer counter, or None when missing or malformed (bool is not a count)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, float) and value.is_integer() and value >= 0:
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _flag(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(token|password|passwd|secret|api_key|authorization|dsn)\s*[:=]\s*([^\s,;]+)"
)
_URL_CREDENTIALS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@")


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _error_text(value: Any) -> str | None:
    text = _text(value)
    if text is None:
        return None
    cleaned = redact_text(text)
    cleaned = _SECRET_ASSIGNMENT.sub(r"\1=[REDACTED]", cleaned)
    return _URL_CREDENTIALS.sub(r"\1[REDACTED]@", cleaned)


def _prefer_report(report_value: Any, raw_value: Any) -> int | None:
    """Interpreted report value when the raw key is present and valid; the report defaults
    missing keys to 0, so the raw presence check keeps absent counters as None."""
    raw = _count(raw_value)
    if raw is None:
        return None
    interpreted = _count(report_value)
    return interpreted if interpreted is not None else raw


def _sweep_entries(raw: Any) -> tuple[SweepHistoryEntry, ...] | None:
    if not isinstance(raw, list):
        return None
    entries: list[SweepHistoryEntry] = []
    for item in raw[-_SWEEP_HISTORY_LIMIT:]:
        if not isinstance(item, dict):
            continue
        entries.append(
            SweepHistoryEntry(
                started_at=_text(item.get("started_at")),
                completed_at=_text(item.get("completed_at")),
                outcome=_text(item.get("outcome")),
                windows_queued=_count(item.get("windows_queued")),
                skip_reason=_text(item.get("skip_reason")),
                error=_error_text(item.get("error")),
            )
        )
    return tuple(entries)


def build_collector_telemetry(status_summary: Any, report: Any = None) -> CollectorTelemetryDetail | None:
    """Map one collector status summary (and its health report) to telemetry counters.

    Pure: no I/O. Returns None when no summary dict is available. Error text is redacted.
    """
    if not isinstance(status_summary, dict):
        return None
    s = status_summary
    tick = getattr(report, "tick_health", None)
    pers = getattr(report, "persistence_health", None)
    recon = getattr(report, "reconciliation_health", None)
    quality = getattr(report, "data_quality_health", None)

    raw_issues = s.get("issue_counts")
    issue_counts: tuple[tuple[str, int], ...] | None = None
    if isinstance(raw_issues, dict):
        issue_counts = tuple(
            sorted(
                (str(code), n)
                for code, n in ((c, _count(v)) for c, v in raw_issues.items())
                if n is not None
            )
        )
    issue_map = dict(issue_counts or ())

    raw_duplicates = s.get("duplicate_ticks")
    if _count(raw_duplicates) is None and issue_counts is not None:
        raw_duplicates = issue_map.get("duplicate_tick", 0)
    duplicate_ticks = _prefer_report(getattr(quality, "duplicate_ticks", None), raw_duplicates)

    late_by_tf = s.get("late_ticks_by_timeframe")
    late_1m = _count(late_by_tf.get("1m")) if isinstance(late_by_tf, dict) else None
    late_5m = _count(late_by_tf.get("5m")) if isinstance(late_by_tf, dict) else None

    genuine_rejected = _count(getattr(quality, "genuine_rejected_ticks", None))
    if genuine_rejected is None or _count(s.get("rejected_ticks")) is None:
        genuine_rejected = None

    pending = s.get("pending_timestamps")
    pending_count = len(pending) if isinstance(pending, list) else None

    sweeps = _sweep_entries(s.get("sweep_history"))
    last_sweep_at = _text(s.get("last_sweep_at"))
    if last_sweep_at is None and recon is not None:
        last_at = getattr(recon, "last_reconcile_at", None)
        last_sweep_at = last_at.isoformat() if isinstance(last_at, datetime) else None
    last_outcome = sweeps[-1].outcome if sweeps else None

    degraded = getattr(report, "degraded_subsystems", None)
    degraded_subsystems = (
        tuple(str(x) for x in degraded) if isinstance(degraded, (tuple, list)) else None
    )

    persistence_error = _error_text(s.get("last_persistence_error"))
    if persistence_error is None:
        persistence_error = _error_text(getattr(pers, "last_error", None))

    return CollectorTelemetryDetail(
        validated_ticks=_count(s.get("validated_ticks")),
        accepted_ticks=_prefer_report(getattr(tick, "accepted_ticks", None), s.get("accepted_ticks")),
        duplicate_ticks=duplicate_ticks,
        rejected_ticks=_prefer_report(getattr(tick, "rejected_ticks", None), s.get("rejected_ticks")),
        genuine_rejected_ticks=genuine_rejected,
        dropped_ticks=_prefer_report(getattr(tick, "dropped_ticks", None), s.get("dropped_ticks")),
        late_ticks=_prefer_report(getattr(tick, "late_ticks", None), s.get("late_ticks")),
        late_ticks_1m=late_1m,
        late_ticks_5m=late_5m,
        disconnect_count=_prefer_report(getattr(tick, "disconnect_count", None), s.get("disconnect_count")),
        reconnect_attempts=_prefer_report(
            getattr(tick, "reconnect_attempts", None), s.get("reconnect_attempts")
        ),
        issue_counts=issue_counts,
        persistence_enabled=_flag(s.get("persistence_enabled")),
        persistence_healthy=_flag(s.get("persistence_healthy")),
        persisted_candles=_prefer_report(getattr(pers, "persisted_candles", None), s.get("persisted_candles")),
        unpersisted_candles=_prefer_report(
            getattr(pers, "unpersisted_candles", None), s.get("unpersisted_candles")
        ),
        pending_timestamp_count=pending_count,
        max_pending_candles=_count(s.get("max_pending_candles")),
        capacity_exhausted=_flag(s.get("capacity_exhausted")),
        overflow_events=_prefer_report(getattr(pers, "overflow_events", None), s.get("overflow_events")),
        backpressure_active=_flag(s.get("backpressure_active")),
        backpressure_episodes=_count(s.get("backpressure_episodes")),
        backpressure_recoveries=_count(s.get("backpressure_recoveries")),
        backpressure_dropped_ticks=_count(s.get("backpressure_dropped_ticks")),
        rejected_candle_enqueues=_count(s.get("rejected_candle_enqueues")),
        rejected_enqueues=_count(s.get("rejected_enqueues")),
        last_persistence_error=persistence_error,
        reconciliation_enabled=_flag(s.get("reconciliation_enabled")),
        reconcile_runs=_prefer_report(getattr(recon, "reconcile_runs", None), s.get("reconcile_runs")),
        sweep_runs=_count(s.get("sweep_runs")),
        last_sweep_at=last_sweep_at,
        last_sweep_outcome=last_outcome,
        sweep_history=sweeps,
        gaps_detected_1m=_count(s.get("gaps_detected_1m")),
        gaps_detected_5m=_count(s.get("gaps_detected_5m")),
        bars_inserted_1m=_count(s.get("bars_inserted_1m")),
        bars_inserted_5m=_count(s.get("bars_inserted_5m")),
        bars_upgraded_1m=_count(s.get("bars_upgraded_1m")),
        bars_upgraded_5m=_count(s.get("bars_upgraded_5m")),
        bars_skipped_1m=_count(s.get("bars_skipped_1m")),
        bars_skipped_5m=_count(s.get("bars_skipped_5m")),
        bars_failed_1m=_count(s.get("bars_failed_1m")),
        bars_failed_5m=_count(s.get("bars_failed_5m")),
        historical_api_calls_total=_count(s.get("historical_api_calls_total")),
        historical_api_calls_succeeded=_count(s.get("historical_api_calls_succeeded")),
        historical_api_calls_failed=_prefer_report(
            getattr(recon, "historical_api_calls_failed", None), s.get("historical_api_calls_failed")
        ),
        degraded_subsystems=degraded_subsystems,
    )


def feed_contract_fields(feed: FeedHealthAssessment, *, source: str) -> dict[str, str]:
    """DashboardSnapshot fields for the M2 admission contract."""
    age = feed.evidence_age_seconds
    return {
        "feed_health_state": feed.state,
        "feed_health_reason": f"{feed.reason_code}: {feed.detail}",
        "paper_admission": feed.admission,
        "paper_admission_reason": "new entries allowed" if feed.admissible
        else f"{feed.state} — {feed.reason_code}: {feed.detail}",
        "feed_recovery_status": feed.recovery,
        "health_evidence_age": "UNKNOWN" if age is None else f"{age:.0f}s",
        "feed_health_source": source,
    }


class DeskEngineBoundary(Protocol):
    """Contract implemented by any engine backend attached to the Desktop UI."""

    def read_dashboard(self) -> DashboardSnapshot:
        """Return the latest dashboard read model."""

    def read_paper_workspace(self) -> PaperWorkspaceSnapshot:
        """Return the PAPER Trading Workspace read model."""

    def read_positions_orders(self) -> PositionsOrdersSnapshot:
        """Return the Positions & Orders read model."""

    def read_trade_journal(self) -> TradeJournalSnapshot:
        """Return the Trade Journal read model."""

    def read_performance(self) -> PerformanceSnapshot:
        """Return the Performance analytics read model."""

    def read_risk_config(self) -> RiskConfigSnapshot:
        """Return the current owner-approved risk configuration."""

    def list_events(self, *, limit: int = 20) -> tuple[SystemEventItem, ...]:
        """Return recent system events."""

    def read_completed_bars(
        self, timeframe: str = "1m", *, limit: int = 240, before: str | None = None
    ) -> CompletedBarsSnapshot:
        """Return completed NIFTY candles from authoritative PostgreSQL persistence."""

    def read_nifty_intelligence(self, *, history_limit: int = 25) -> NiftyIntelligenceSnapshot:
        """Return live NIFTY index intelligence and persisted decision history."""

    def read_trade_decision(self) -> TradeDecisionSnapshot:
        """Return deterministic NIFTY Trade Decision Engine v1 evaluation and history."""

    def send_command(self, command: DeskCommand) -> DeskCommandResult:
        """Validate and execute a permitted supervisory command."""

    def subscribe(
        self, callback: Callable[[DashboardSnapshot], None]
    ) -> Callable[[], None]:
        """Register a listener for dashboard updates; returns an unsubscribe callable."""

    def notify_ui_closing(self) -> None:
        """Handle UI window shutdown without terminating any independent engine."""


class LocalDeskEngineBoundary:
    """Read-only operational telemetry boundary over existing monitoring & config artifacts."""

    def __init__(
        self,
        *,
        project_root: Path | None = None,
        calendar: NseMarketCalendar | None = None,
        now_fn: Callable[[], datetime] | None = None,
        paper_app: Any | None = None,
        journal_path: Path | None = None,
        order_ledger_path: Path | None = None,
    ) -> None:
        self._root = (
            Path(project_root)
            if project_root is not None
            else Path(__file__).resolve().parents[2]
        )
        self._now_fn = now_fn or (lambda: datetime.now(IST))
        self._calendar = calendar or self._load_calendar()
        self._health_monitor = OperationalFeedHealthMonitor(self._calendar)
        self._feed_guard = FeedAdmissionGuard()
        self._paper_app = paper_app
        self._journal_path = (
            Path(journal_path)
            if journal_path is not None
            else (self._root / "data" / "paper_session.sqlite")
        )
        self._order_ledger_path = (
            Path(order_ledger_path) if order_ledger_path is not None else None
        )
        self._listeners: list[Callable[[DashboardSnapshot], None]] = []
        self._ui_closed = False

    def _load_calendar(self) -> NseMarketCalendar:
        cal_path = self._root / "config" / "nse_calendar.json"
        if cal_path.exists():
            try:
                return NseMarketCalendar.from_json_file(cal_path)
            except Exception:  # noqa: BLE001 - fall back to default calendar if unreadable
                pass
        if DEFAULT_CALENDAR_PATH.exists():
            try:
                return NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
            except Exception:  # noqa: BLE001
                pass
        return NseMarketCalendar()

    @property
    def desk_config_path(self) -> Path:
        return self._root / "config" / "operator" / "desk_config.json"

    @property
    def supervisor_lock_path(self) -> Path:
        return self._root / "logs" / "nifty_collector_supervisor.lock"

    @property
    def collector_status_path(self) -> Path:
        return self._root / "logs" / "nifty_collector_status.jsonl"

    @property
    def alerts_log_path(self) -> Path:
        return self._root / "logs" / "nifty_monitoring_alerts.jsonl"

    @property
    def supervisor_state_path(self) -> Path:
        return self._root / "logs" / "nifty_collector_supervisor_state.json"

    def read_paper_workspace(self) -> PaperWorkspaceSnapshot:
        """Return the PAPER Trading Workspace read model."""

    def read_positions_orders(self) -> PositionsOrdersSnapshot:
        """Return the Positions & Orders read model."""

    def read_trade_journal(self) -> TradeJournalSnapshot:
        """Return the Trade Journal read model."""

    def read_performance(self) -> PerformanceSnapshot:
        """Return the Performance analytics read model."""

    def read_risk_config(self) -> RiskConfigSnapshot:
        path = self.desk_config_path
        if not path.exists():
            return RiskConfigSnapshot(
                loaded=False,
                owner_approved=False,
                environment="UNKNOWN",
                config_path=str(path),
                settings={},
                error="desk_config_missing",
                data_source=DATA_SOURCE_READ_ONLY,
            )
        try:
            payload = load_desk_config_payload(path)
        except OwnerInputError as exc:
            return RiskConfigSnapshot(
                loaded=False,
                owner_approved=False,
                environment="UNKNOWN",
                config_path=str(path),
                settings={},
                error=str(exc),
                data_source=DATA_SOURCE_READ_ONLY,
            )
        return RiskConfigSnapshot(
            loaded=True,
            owner_approved=payload.get("owner_approved") is True,
            environment=str(payload.get("environment", "UNKNOWN")),
            config_path=str(path),
            settings=dict(payload.get("risk_settings") or {}),
            raw_payload=dict(payload),
            error=None,
            data_source=DATA_SOURCE_READ_ONLY,
        )

    def _read_last_status_record(self) -> tuple[dict[str, Any] | None, str]:
        """Return (status_dict, telemetry_status) via bounded tail-read from EOF."""
        self._last_status_kind = None
        path = self.collector_status_path
        if not path.exists():
            return None, "UNAVAILABLE"
        try:
            with path.open("rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                if size == 0:
                    return None, "UNAVAILABLE"
                chunk_size = 65536
                non_empty: list[str] = []
                while True:
                    offset = max(0, size - chunk_size)
                    fh.seek(offset, 0)
                    raw_bytes = fh.read(size - offset)
                    text = raw_bytes.decode("utf-8", errors="replace")
                    if offset > 0:
                        nl = text.find("\n")
                        text = text[nl + 1 :] if nl >= 0 else ""
                    non_empty = [ln.strip() for ln in text.splitlines() if ln.strip()]
                    if non_empty or offset == 0:
                        break
                    chunk_size *= 2
        except OSError:
            return None, "UNAVAILABLE"
        if not non_empty:
            return None, "UNAVAILABLE"
        # Inspect the newest non-empty line first; if malformed, report MALFORMED rather than masking it.
        latest_raw = non_empty[-1]
        try:
            parsed = json.loads(latest_raw)
        except json.JSONDecodeError:
            return None, "MALFORMED"
        if not isinstance(parsed, dict) or not isinstance(parsed.get("status"), dict):
            return None, "MALFORMED"
        self._last_status_kind = str(parsed.get("event") or "status")
        return parsed["status"], "OK"

    def _read_all_alerts(self) -> list[dict[str, Any]]:
        """Newest-last alert records from a bounded tail of the alert log."""
        path = self.alerts_log_path
        if not path.exists():
            return []
        return read_tail_records(path, max_records=ALERT_TAIL_RECORDS, max_bytes=ALERT_TAIL_BYTES)

    def _status_log_age_seconds(self, now: datetime) -> float | None:
        try:
            age = now.timestamp() - self.collector_status_path.stat().st_mtime
        except OSError:
            return None
        return None if age < 0 else age

    def _operational_status(
        self,
        *,
        now: datetime,
        lock_active: bool,
        alerts: list[dict[str, Any]],
        status_summary: dict[str, Any] | None,
        persistence_state: str | None,
    ) -> OperationalStatus:
        from src.monitoring.paper_health_providers import COLLECTOR_STATUS_MAX_AGE_SECONDS

        return derive_operational_status(
            now=now,
            supervisor_alive=lock_active,
            status_age_seconds=self._status_log_age_seconds(now) if status_summary is not None else None,
            last_status_kind=getattr(self, "_last_status_kind", None) if status_summary is not None else None,
            status_max_age_seconds=float(COLLECTOR_STATUS_MAX_AGE_SECONDS),
            persistence_state=persistence_state,
            alerts=alerts,
            state_file=read_supervisor_state(self.supervisor_state_path),
        )

    def list_events(self, *, limit: int = 20, _alerts: list[dict[str, Any]] | None = None) -> tuple[SystemEventItem, ...]:
        records = _alerts if _alerts is not None else self._read_all_alerts()
        items: list[SystemEventItem] = []
        for rec in reversed(records):
            if len(items) >= limit:
                break
            items.append(
                SystemEventItem(
                    timestamp=str(rec.get("occurred_at", "UNKNOWN")),
                    severity=str(rec.get("severity", "INFO")),
                    source=str(rec.get("source", "nifty_monitoring")),
                    message=str(rec.get("message", rec.get("event_type", "event"))),
                    event_type=str(rec.get("event_type", "")),
                    data_source=DATA_SOURCE_READ_ONLY,
                )
            )
        return tuple(items)

    def read_dashboard(self) -> DashboardSnapshot:
        now = self._now_fn()
        # The lock proves only that a supervisor process is alive, never that the collector runs.
        lock_active = SingleInstanceCollectorLock(
            self.supervisor_lock_path
        ).is_locked_by_other()
        status_summary, read_status = self._read_last_status_record()
        alerts = self._read_all_alerts()
        ops = self._operational_status(
            now=now,
            lock_active=lock_active,
            alerts=alerts,
            status_summary=status_summary,
            persistence_state=None,
        )
        supervisor_state = ops.supervisor.state
        collector_state = ops.collector.state
        recovery_attempts = ops.restart_count
        last_recovery_event = ops.last_recovery_event
        recovery_failed = ops.recovery_failed
        collector_live = collector_state == COLLECTOR_RUNNING

        events = self.list_events(limit=10, _alerts=alerts)
        events_source = DATA_SOURCE_READ_ONLY if events else DATA_SOURCE_UNAVAILABLE

        if status_summary is not None:
            report = self._health_monitor.assess(
                symbol="NIFTY",
                as_of=now,
                collector_summary=status_summary,
            )
            telemetry_source = DATA_SOURCE_LIVE if collector_live else DATA_SOURCE_READ_ONLY
            telemetry_status = "LIVE_COLLECTOR" if collector_live else "HISTORICAL_LOG"

            # Kite prices may not be read back from the persisted status log (older lines still
            # carry latest_price); live spot comes from the engine's in-memory analysis instead.
            nifty_spot = "NOT AVAILABLE"

            last_tick_dt = report.tick_health.last_tick_at
            last_tick_str = (
                last_tick_dt.isoformat() if last_tick_dt is not None else "NOT AVAILABLE"
            )
            tick_age_val = report.tick_health.tick_age_seconds
            tick_age_str = (
                f"{tick_age_val:.1f}s" if tick_age_val is not None else "UNKNOWN"
            )
            accepted_ticks = report.tick_health.accepted_ticks
            if not collector_live:
                md_conn = "DISCONNECTED"
            elif status_summary.get("error") and report.tick_health.connection_state != "CONNECTED":
                md_conn = "ERROR"
            else:
                md_conn = report.tick_health.connection_state

            last_1m = report.candle_health.last_completed_1m_at
            last_5m = report.candle_health.last_completed_5m_at
            last_1m_str = last_1m.isoformat() if last_1m is not None else "NOT AVAILABLE"
            last_5m_str = last_5m.isoformat() if last_5m is not None else "NOT AVAILABLE"

            candle_warns = tuple(
                r for r in report.reasons if "candle" in r
            )
            if candle_warns:
                candle_freshness = f"STALE ({', '.join(candle_warns)})"
            else:
                candle_freshness = (
                    f"OK (forming 1m={report.candle_health.forming_1m_count}, "
                    f"5m={report.candle_health.forming_5m_count})"
                )

            p_health = report.persistence_health
            r_health = report.reconciliation_health
            persistence_enabled: bool | None = p_health.enabled
            persistence_state = p_health.state
            persisted_candles: int | None = p_health.persisted_candles
            unpersisted_candles: int | None = p_health.unpersisted_candles
            last_persistence_error = p_health.last_error
            reconciliation_state = r_health.state
            feed_overall_state = report.overall_state
            feed_status_display = describe_feed_status(report)
            if feed_overall_state == HEALTH_HEALTHY and reconciliation_state == STATE_RECONCILING:
                # M2 keeps in-progress reconciliation out of the overall state; it is not HEALTHY.
                feed_status_display = "RECONCILING (historical candle reconciliation in progress)"
                feed_display_kind = STATE_RECONCILING
            else:
                feed_display_kind = feed_overall_state
            data_quality_detail = describe_data_quality(report)
            duplicate_ticks: int | None = report.data_quality_health.duplicate_ticks
            health_reasons = report.reasons
            session_status = f"{report.session_type} ({'OPEN' if report.is_market_open else 'CLOSED'})"
            collector_telemetry = build_collector_telemetry(status_summary, report)
        else:
            telemetry_source = DATA_SOURCE_UNAVAILABLE
            telemetry_status = read_status
            nifty_spot = "NOT AVAILABLE"
            last_tick_str = "NOT AVAILABLE"
            tick_age_str = "UNKNOWN"
            accepted_ticks = None
            md_conn = "ERROR" if read_status == "MALFORMED" else "DISCONNECTED"
            last_1m_str = "NOT AVAILABLE"
            last_5m_str = "NOT AVAILABLE"
            candle_freshness = "UNKNOWN"
            candle_warns = ()
            persistence_enabled = None
            persistence_state = "UNKNOWN"
            persisted_candles = None
            unpersisted_candles = None
            last_persistence_error = None
            reconciliation_state = "UNKNOWN"
            feed_overall_state = HEALTH_UNKNOWN
            feed_status_display = HEALTH_UNKNOWN
            feed_display_kind = HEALTH_UNKNOWN
            data_quality_detail = "UNKNOWN"
            duplicate_ticks = None
            health_reasons = (
                ("collector_status_malformed",)
                if read_status == "MALFORMED"
                else ("collector_status_unavailable",)
            )
            session_status = "UNKNOWN"
            collector_telemetry = None

        if collector_live:
            engine_status = "SUPERVISED COLLECTOR ACTIVE (UI independent)"
        elif lock_active:
            engine_status = f"SUPERVISOR {supervisor_state}; COLLECTOR {collector_state} (UI independent)"
        else:
            engine_status = "IDLE (no active collector lock)"

        database = ops.database
        if database.state == "UNKNOWN" and collector_live and status_summary is not None:
            database = replace(database, state=str(persistence_state),
                               detail="collector persistence (fresh)", source="STATUS_LOG")

        feed = self._assess_feed_contract(report if status_summary is not None else None,
                                          lock_active, now)
        feed_source = DATA_SOURCE_READ_ONLY

        open_positions: tuple[OpenPositionSummary, ...] = (
            OpenPositionSummary(
                symbol="NOT AVAILABLE (no PAPER session attached)",
                side="-",
                quantity=0,
                entry_price="-",
                mark_price="-",
                unrealized_pnl="-",
                data_source=DATA_SOURCE_MOCK,
            ),
        )
        positions_source = DATA_SOURCE_MOCK
        todays_trade_count: int | None = None
        todays_pnl = "NOT AVAILABLE"
        pnl_source = DATA_SOURCE_UNAVAILABLE

        if self._paper_app is not None:
            try:
                p_snap = self._paper_app.snapshot()
                p_open = p_snap.get("open_position")
                if isinstance(p_open, dict):
                    open_positions = (
                        OpenPositionSummary(
                            symbol=str(p_open.get("symbol", "UNKNOWN")),
                            side=str(p_open.get("option_type", "LONG")),
                            quantity=int(p_open.get("quantity", 0)),
                            entry_price=str(p_open.get("entry_premium", "-")),
                            mark_price=str(p_open.get("current_premium") or "-"),
                            unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
                            data_source=DATA_SOURCE_LIVE,
                        ),
                    )
                else:
                    open_positions = ()
                positions_source = DATA_SOURCE_LIVE
                pnl_dict = p_snap.get("pnl") or {}
                todays_trade_count = pnl_dict.get("trades_today")
                realised = pnl_dict.get("realised")
                todays_pnl = str(realised) if realised is not None else "0.00"
                pnl_source = DATA_SOURCE_LIVE
                engine_feed = p_snap.get("feed_health")
                if engine_feed is not None:
                    # The engine's own assessment is authoritative for admission when attached.
                    feed = assessment_from_mapping(engine_feed)
                    feed_source = DATA_SOURCE_LIVE
            except Exception:  # noqa: BLE001
                pass

        return DashboardSnapshot(
            refreshed_at=now,
            telemetry_status=telemetry_status,
            nifty_spot=nifty_spot,
            last_tick_at=last_tick_str,
            tick_age_display=tick_age_str,
            accepted_ticks=accepted_ticks,
            market_session_status=session_status,
            market_data_connection=md_conn,
            market_data_source=telemetry_source,
            latest_1m_timestamp=last_1m_str,
            latest_5m_timestamp=last_5m_str,
            candle_freshness_status=candle_freshness,
            candle_warnings=candle_warns,
            candle_source=telemetry_source,
            persistence_enabled=persistence_enabled,
            persistence_health_state=persistence_state,
            persisted_candles=persisted_candles,
            unpersisted_candles=unpersisted_candles,
            last_persistence_error=last_persistence_error,
            reconciliation_health_state=reconciliation_state,
            persistence_source=telemetry_source,
            supervisor_state=supervisor_state,
            collector_process_state=collector_state,
            recovery_attempt_count=recovery_attempts,
            last_recovery_event=last_recovery_event,
            recovery_failed=recovery_failed,
            supervisor_source=DATA_SOURCE_READ_ONLY,
            feed_overall_state=feed_overall_state,
            health_reasons=health_reasons,
            trading_engine_status=engine_status,
            engine_lifecycle_independent=True,
            engine_status_source=DATA_SOURCE_READ_ONLY,
            broker_connection_status="DISABLED (Read-only / PAPER)",
            broker_status_source=DATA_SOURCE_READ_ONLY,
            trading_mode=execution_mode(),
            real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
            order_mutation_enabled=bool(order_mutation_enabled()),
            open_positions=open_positions,
            positions_source=positions_source,
            todays_trade_count=todays_trade_count,
            todays_pnl=todays_pnl,
            pnl_source=pnl_source,
            recent_events=events,
            events_source=events_source,
            feed_status_display=feed_status_display,
            data_quality_detail=data_quality_detail,
            duplicate_ticks=duplicate_ticks,
            collector_telemetry=collector_telemetry,
            feed_display_kind=feed_display_kind,
            database_state=database.state,
            database_detail=database.detail,
            collector_detail=ops.collector.detail,
            supervisor_detail=ops.supervisor.detail,
            **feed_contract_fields(feed, source=feed_source),
        )

    def _assess_feed_contract(self, report: Any, lock_active: bool, now: datetime) -> FeedHealthAssessment:
        """Shared M2 admission contract over the same evidence the supervisor's gate uses.

        Liveness is the supervisor lock; freshness is the status log's write time against the
        supervisor's collector status bound. Re-reading an unchanged log never confirms recovery.
        """
        from src.monitoring.paper_health_providers import COLLECTOR_STATUS_MAX_AGE_SECONDS

        age: float | None = None
        token: int | None = None
        try:
            st = self.collector_status_path.stat()
            age = now.timestamp() - st.st_mtime
            token = st.st_mtime_ns
            if age < 0:
                age, token = None, None
        except OSError:
            pass
        fresh = None if age is None else age <= COLLECTOR_STATUS_MAX_AGE_SECONDS
        assessment = classify_feed_health(evidence_from_report(
            report, collector_alive=bool(lock_active), evidence_fresh=fresh,
            evidence_age_seconds=None if age is None else round(age, 1)))
        return self._feed_guard.evaluate(assessment, evidence_token=token)

    def read_paper_workspace(self) -> PaperWorkspaceSnapshot:
        """Read-only snapshot of the PAPER trading pipeline and evaluation state."""
        now = self._now_fn()
        dash = self.read_dashboard()
        risk_cfg = self.read_risk_config()
        per_trade = str(risk_cfg.settings.get("per_trade_risk", "UNKNOWN"))
        daily_loss = str(risk_cfg.settings.get("daily_loss_ceiling", "UNKNOWN"))
        max_exp = str(risk_cfg.settings.get("max_exposure", "UNKNOWN"))

        if self._paper_app is None:
            return PaperWorkspaceSnapshot(
                refreshed_at=now,
                paper_available=False,
                data_source=DATA_SOURCE_UNAVAILABLE,
                nifty_spot=dash.nifty_spot,
                market_timestamp=dash.last_tick_at,
                underlying_state=dash.market_data_connection,
                options_market_allowed=None,
                options_market_reason="NOT AVAILABLE (no PAPER session attached)",
                feed_overall_state=dash.feed_overall_state,
                lifecycle_phase="UNATTACHED",
                evaluation_status="NOT AVAILABLE",
                sentiment_bias="NOT AVAILABLE",
                candidate_symbol="NOT AVAILABLE",
                entry_rationale="Attach a LivePaperApplication service to observe evaluations.",
                signal_timestamp="NOT AVAILABLE",
                candidates=(),
                risk_decision="NOT AVAILABLE",
                risk_reason="NOT AVAILABLE",
                risk_confirmed=False,
                risk_profile_id="UNKNOWN",
                per_trade_risk=per_trade,
                daily_loss_ceiling=daily_loss,
                max_exposure=max_exp,
                session_state="UNATTACHED",
                controller_state="NOT AVAILABLE",
                runtime_state="NOT AVAILABLE",
                admits_allowed=False,
                execution_mode=execution_mode(),
                real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
                order_mutation_enabled=bool(order_mutation_enabled()),
                open_position=None,
                stop_premium="-",
                target_premium="-",
                trades_today=None,
                realised_pnl="NOT AVAILABLE",
                unrealised_pnl="NOT AVAILABLE",
                recent_activity=(),
                error=None,
            )

        try:
            snap = self._paper_app.snapshot()
        except Exception as exc:  # noqa: BLE001
            return PaperWorkspaceSnapshot(
                refreshed_at=now,
                paper_available=False,
                data_source=DATA_SOURCE_UNAVAILABLE,
                nifty_spot=dash.nifty_spot,
                market_timestamp=dash.last_tick_at,
                underlying_state="UNKNOWN",
                options_market_allowed=None,
                options_market_reason=f"SNAPSHOT_ERROR ({type(exc).__name__})",
                feed_overall_state=dash.feed_overall_state,
                lifecycle_phase="UNKNOWN",
                evaluation_status="UNKNOWN",
                sentiment_bias="UNKNOWN",
                candidate_symbol="UNKNOWN",
                entry_rationale="UNKNOWN",
                signal_timestamp="UNKNOWN",
                candidates=(),
                risk_decision="UNKNOWN",
                risk_reason=str(exc),
                risk_confirmed=False,
                risk_profile_id="UNKNOWN",
                per_trade_risk=per_trade,
                daily_loss_ceiling=daily_loss,
                max_exposure=max_exp,
                session_state="ERROR",
                controller_state="UNKNOWN",
                runtime_state="UNKNOWN",
                admits_allowed=False,
                execution_mode=execution_mode(),
                real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
                order_mutation_enabled=bool(order_mutation_enabled()),
                open_position=None,
                stop_premium="-",
                target_premium="-",
                trades_today=None,
                realised_pnl="UNKNOWN",
                unrealised_pnl="UNKNOWN",
                recent_activity=(),
                error=f"{type(exc).__name__}: {exc}",
            )

        underlying = snap.get("underlying") or {}
        options_mkt = snap.get("options_market") or {}
        life = snap.get("lifecycle") or {}
        sig = snap.get("trade_signal") or {}
        pnl = snap.get("pnl") or {}
        risk_conf = snap.get("risk_confirmation") or {}
        raw_cands = snap.get("candidates") or []

        candidates = tuple(
            PaperCandidateItem(
                trace_id=str(c.get("trace_id") or "-"),
                status=str(c.get("status") or "UNKNOWN"),
                reason_code=str(c.get("reason_code") or "-"),
                selected_symbol=str(c.get("selected_symbol") or "-"),
                bias=str(c.get("bias") or "-"),
                sizing_reason=str(c.get("sizing_reason") or "-"),
                reason_detail=str(c.get("reason_detail") or "-"),
            )
            for c in raw_cands
            if isinstance(c, dict)
        )

        p_open = snap.get("open_position")
        open_pos: OpenPositionSummary | None = None
        stop_prem = "-"
        target_prem = "-"
        if isinstance(p_open, dict):
            open_pos = OpenPositionSummary(
                symbol=str(p_open.get("symbol") or "UNKNOWN"),
                side=str(p_open.get("option_type") or "LONG"),
                quantity=int(p_open.get("quantity") or 0),
                entry_price=str(p_open.get("entry_premium") or "-"),
                mark_price=str(p_open.get("current_premium") or "-"),
                unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
                data_source=DATA_SOURCE_LIVE,
            )
            stop_prem = str(p_open.get("stop_premium") or "-")
            target_prem = str(p_open.get("target_premium") or "-")

        activity_lines = tuple(
            str(a.get("message") or a) if isinstance(a, dict) else str(a)
            for a in (snap.get("activity") or [])[:12]
        )

        return PaperWorkspaceSnapshot(
            refreshed_at=now,
            paper_available=True,
            data_source=DATA_SOURCE_LIVE,
            nifty_spot=str(underlying.get("last_close") or dash.nifty_spot),
            market_timestamp=str(underlying.get("last_bar_at") or dash.last_tick_at),
            underlying_state=str(underlying.get("state") or dash.market_data_connection),
            options_market_allowed=options_mkt.get("allowed"),
            options_market_reason=str(options_mkt.get("reason_code") or "OK"),
            feed_overall_state=dash.feed_overall_state,
            lifecycle_phase=str(life.get("phase") or "FLAT"),
            evaluation_status=str(sig.get("status") or life.get("last_trace_status") or "NONE"),
            sentiment_bias=str(sig.get("bias") or "NONE"),
            candidate_symbol=str(sig.get("selected_symbol") or life.get("open_symbol") or "NONE"),
            entry_rationale=str(sig.get("reason_detail") or life.get("last_trace_reason") or "NONE"),
            signal_timestamp=str(sig.get("evaluated_at") or snap.get("last_evaluation_at") or "NONE"),
            candidates=candidates,
            risk_decision=str(sig.get("status") or life.get("last_trace_status") or "NONE"),
            risk_reason=str(sig.get("reason_code") or life.get("last_trace_reason") or "NONE"),
            risk_confirmed=bool(risk_conf.get("confirmed", False)),
            risk_profile_id=str(snap.get("active_risk_profile_id") or "UNCONFIRMED"),
            per_trade_risk=per_trade,
            daily_loss_ceiling=daily_loss,
            max_exposure=max_exp,
            session_state=str(snap.get("app_state") or "UNKNOWN"),
            controller_state=str(snap.get("controller_state") or "NONE"),
            runtime_state=str(snap.get("runtime_state") or "NONE"),
            admits_allowed=bool(snap.get("admits_allowed", False)),
            execution_mode=str(snap.get("execution_mode") or execution_mode()),
            real_execution_available=bool(REAL_EXECUTION_AVAILABLE),
            order_mutation_enabled=bool(order_mutation_enabled()),
            open_position=open_pos,
            stop_premium=stop_prem,
            target_premium=target_prem,
            trades_today=pnl.get("trades_today"),
            realised_pnl=str(pnl.get("realised")) if pnl.get("realised") is not None else "0.00",
            unrealised_pnl=str(pnl.get("unrealised")) if pnl.get("unrealised") is not None else "0.00",
            recent_activity=activity_lines,
            error=snap.get("reason"),
        )

    def _load_journal_data(
        self,
    ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[dict[str, Any]]]:
        if not self._journal_path.exists():
            raise FileNotFoundError(f"paper journal missing: {self._journal_path}")
        repo = SqliteOptionsPaperRepository(self._journal_path)
        try:
            trades = repo.list_trades()
            cands = {
                str(c.get("trace_id")): c
                for c in repo.list_candidates()
                if c.get("trace_id")
            }
            events = repo.list_events()
            return trades, cands, events
        finally:
            repo.close()

    def read_positions_orders(self) -> PositionsOrdersSnapshot:
        now = self._now_fn()
        positions: list[OpenPositionSummary] = []
        orders: list[OrderRecordView] = []
        stop_prem = "NOT AVAILABLE"
        target_prem = "NOT AVAILABLE"
        entry_time = "NOT AVAILABLE"
        errors: list[str] = []
        source = DATA_SOURCE_READ_ONLY

        # 1. Open PAPER position from attached LivePaperApplication or persisted OPEN trades
        if self._paper_app is not None:
            try:
                p_snap = self._paper_app.snapshot()
                p_open = p_snap.get("open_position")
                if isinstance(p_open, dict):
                    positions.append(
                        OpenPositionSummary(
                            symbol=str(p_open.get("symbol") or "UNKNOWN"),
                            side=str(p_open.get("option_type") or "LONG"),
                            quantity=int(p_open.get("quantity") or 0),
                            entry_price=str(p_open.get("entry_premium") or "-"),
                            mark_price=str(p_open.get("current_premium") or "-"),
                            unrealized_pnl=str(p_open.get("unrealised_pnl") or "0.00"),
                            data_source="PAPER_SIMULATED",
                        )
                    )
                    stop_prem = str(p_open.get("stop_premium") or "NOT AVAILABLE")
                    target_prem = str(p_open.get("target_premium") or "NOT AVAILABLE")
                    entry_time = str(p_open.get("entry_time") or "NOT AVAILABLE")
                    source = DATA_SOURCE_LIVE
            except Exception as exc:  # noqa: BLE001
                errors.append(f"paper_app: {type(exc).__name__}")

        # 2. Execution ledger records if an order ledger path is configured & exists
        if self._order_ledger_path is not None and self._order_ledger_path.exists():
            ledger = BrokerOrderLedger(self._order_ledger_path)
            try:
                for rec in ledger.list_orders():
                    auth = rec.authorisation_payload or {}
                    rem = max(0, int(rec.authorised_qty) - int(rec.filled_qty))
                    orders.append(
                        OrderRecordView(
                            order_id=rec.client_order_id,
                            instrument=str(auth.get("tradingsymbol") or auth.get("symbol") or "UNKNOWN"),
                            side=str(auth.get("side") or "UNKNOWN"),
                            quantity=int(rec.authorised_qty),
                            order_type=str(auth.get("order_type") or rec.intent_type),
                            status=rec.state,
                            requested_price=str(auth.get("limit_price") or "MARKET"),
                            average_fill_price=str(rec.average_fill_price or "NOT AVAILABLE"),
                            filled_qty=int(rec.filled_qty),
                            remaining_qty=rem,
                            rejection_reason=str(
                                (rec.broker_payload or {}).get("status_message") or "-"
                            ),
                            trade_or_session_id=rec.authorisation_id,
                            data_source="EXECUTION_LEDGER",
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"ledger: {type(exc).__name__}")
            finally:
                ledger.close()

        # 3. Persisted PAPER trades (populate OPEN position if not from live app, plus PAPER_SIMULATED orders)
        has_ledger_orders = bool(orders)
        if self._journal_path.exists():
            try:
                trades, _, _ = self._load_journal_data()
                for t in trades:
                    tid = str(t.get("trade_id") or "UNKNOWN")
                    sym = str(t.get("symbol") or "UNKNOWN")
                    qty = int(t.get("quantity") or 0)
                    status = str(t.get("status") or "UNKNOWN")
                    if status == "OPEN" and not positions:
                        positions.append(
                            OpenPositionSummary(
                                symbol=sym,
                                side=str(t.get("option_type") or "LONG"),
                                quantity=qty,
                                entry_price=str(t.get("entry_premium") or "-"),
                                mark_price="NOT AVAILABLE",
                                unrealized_pnl="NOT AVAILABLE",
                                data_source="PAPER_SIMULATED",
                            )
                        )
                        stop_prem = str(t.get("stop_premium") or "NOT AVAILABLE")
                        target_prem = str(t.get("target_premium") or "NOT AVAILABLE")
                        entry_time = str(t.get("entry_time") or "NOT AVAILABLE")
                    if not has_ledger_orders:
                        orders.append(
                            OrderRecordView(
                                order_id=f"PAPER-{tid}-ENTRY",
                                instrument=sym,
                                side="BUY",
                                quantity=qty,
                                order_type="PAPER_SIMULATED",
                                status="FILLED_SIMULATED",
                                requested_price=str(t.get("entry_premium") or "-"),
                                average_fill_price=str(t.get("entry_premium") or "-"),
                                filled_qty=qty,
                                remaining_qty=0,
                                rejection_reason="-",
                                trade_or_session_id=tid,
                                data_source="PAPER_SIMULATED",
                            )
                        )
                        if status == "CLOSED":
                            orders.append(
                                OrderRecordView(
                                    order_id=f"PAPER-{tid}-EXIT",
                                    instrument=sym,
                                    side="SELL",
                                    quantity=qty,
                                    order_type="PAPER_SIMULATED",
                                    status="FILLED_SIMULATED",
                                    requested_price=str(t.get("exit_premium") or "-"),
                                    average_fill_price=str(t.get("exit_premium") or "-"),
                                    filled_qty=qty,
                                    remaining_qty=0,
                                    rejection_reason=str(t.get("exit_reason") or "-"),
                                    trade_or_session_id=tid,
                                    data_source="PAPER_SIMULATED",
                                )
                            )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"journal: {type(exc).__name__}")

        return PositionsOrdersSnapshot(
            refreshed_at=now,
            positions=tuple(positions),
            orders=tuple(orders),
            stop_premium=stop_prem,
            target_premium=target_prem,
            entry_time=entry_time,
            data_source=source if not errors else DATA_SOURCE_UNAVAILABLE,
            error="; ".join(errors) if errors else None,
        )

    def read_trade_journal(self) -> TradeJournalSnapshot:
        now = self._now_fn()
        try:
            trades, cands, events = self._load_journal_data()
        except Exception as exc:  # noqa: BLE001
            return TradeJournalSnapshot(
                refreshed_at=now,
                trades=(),
                journal_path=str(self._journal_path),
                data_source=DATA_SOURCE_UNAVAILABLE,
                error=f"{type(exc).__name__}: {exc}",
            )

        events_by_trade: dict[str, list[str]] = {}
        for ev in events:
            payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else ev
            tid = str(payload.get("trade_id") or "")
            if tid:
                ev_type = str(
                    payload.get("event_type")
                    or ev.get("key")
                    or ev.get("event_key")
                    or "EVENT"
                )
                ev_ts = str(payload.get("timestamp") or payload.get("occurred_at") or "")
                events_by_trade.setdefault(tid, []).append(
                    f"[{ev.get('seq')}] {ev_type} @ {ev_ts}"
                )

        rows: list[JournalTradeRecord] = []
        for t in trades:
            tid = str(t.get("trade_id") or "UNKNOWN")
            trace_id = str(t.get("trace_id") or "NOT AVAILABLE")
            cand = cands.get(trace_id, {})
            net_raw = t.get("net_pnl")
            status = str(t.get("status") or "UNKNOWN")
            if status == "OPEN":
                outcome = "OPEN"
            elif net_raw is not None:
                try:
                    val = float(str(net_raw))
                    outcome = "WIN" if val > 0 else ("LOSS" if val < 0 else "BREAKEVEN")
                except ValueError:
                    outcome = status
            else:
                outcome = status

            rows.append(
                JournalTradeRecord(
                    trade_id=tid,
                    session_id=str(t.get("session_id") or "NOT AVAILABLE"),
                    instrument=str(t.get("symbol") or "UNKNOWN"),
                    direction=str(t.get("option_type") or "LONG"),
                    entry_time=str(t.get("entry_time") or "NOT AVAILABLE"),
                    exit_time=str(t.get("exit_time") or "NOT AVAILABLE"),
                    entry_price=str(t.get("entry_premium") or "NOT AVAILABLE"),
                    exit_price=str(t.get("exit_premium") or "NOT AVAILABLE"),
                    quantity=int(t.get("quantity") or 0),
                    gross_pnl=str(t.get("gross_pnl") or "NOT AVAILABLE"),
                    charges=str(t.get("transaction_costs") or t.get("charges") or "NOT AVAILABLE"),
                    slippage=str(t.get("slippage_costs") or t.get("slippage") or "NOT AVAILABLE"),
                    net_pnl=str(net_raw if net_raw is not None else "NOT AVAILABLE"),
                    setup_rationale=str(
                        cand.get("reason_detail") or t.get("entry_rationale") or "NOT AVAILABLE"
                    ),
                    trace_id=trace_id,
                    risk_decision=str(cand.get("status") or t.get("risk_decision") or "ADMITTED"),
                    exit_reason=str(t.get("exit_reason") or "NOT AVAILABLE"),
                    outcome=outcome,
                    events=tuple(events_by_trade.get(tid, ())),
                )
            )

        return TradeJournalSnapshot(
            refreshed_at=now,
            trades=tuple(rows),
            journal_path=str(self._journal_path),
            data_source=DATA_SOURCE_READ_ONLY,
            error=None,
        )

    def read_performance(self) -> PerformanceSnapshot:
        now = self._now_fn()
        try:
            trades, _, _ = self._load_journal_data()
            report = analyze_trades(trades)
        except (FileNotFoundError, PaperJournalError, AnalyticsError, Exception) as exc:  # noqa: BLE001
            return PerformanceSnapshot(
                refreshed_at=now,
                mode="PAPER",
                period_label="UNAVAILABLE",
                closed_trades=0,
                open_trades_excluded=0,
                winning_trades=0,
                losing_trades=0,
                breakeven_trades=0,
                win_rate="NOT AVAILABLE",
                total_gross_pnl="NOT AVAILABLE",
                total_charges="NOT AVAILABLE",
                total_net_pnl="NOT AVAILABLE",
                average_win="NOT AVAILABLE",
                average_loss="NOT AVAILABLE",
                largest_winner="NOT AVAILABLE",
                largest_loser="NOT AVAILABLE",
                max_drawdown="NOT AVAILABLE",
                profit_factor="NOT AVAILABLE",
                data_source=DATA_SOURCE_UNAVAILABLE,
                error=f"{type(exc).__name__}: {exc}",
            )

        if report.equity_curve:
            start_dt = report.equity_curve[0].exit_time.strftime("%Y-%m-%d")
            end_dt = report.equity_curve[-1].exit_time.strftime("%Y-%m-%d")
            period = f"PAPER-only ({start_dt} to {end_dt})"
        else:
            period = "PAPER-only (no closed trades)"

        win_rate_txt = (
            f"{(float(report.win_rate) * 100):.2f}%"
            if report.win_rate is not None
            else "NOT AVAILABLE"
        )
        return PerformanceSnapshot(
            refreshed_at=now,
            mode=report.mode,
            period_label=period,
            closed_trades=report.closed_trades,
            open_trades_excluded=report.open_trades_excluded,
            winning_trades=report.winning_trades,
            losing_trades=report.losing_trades,
            breakeven_trades=report.breakeven_trades,
            win_rate=win_rate_txt,
            total_gross_pnl=str(report.total_gross_pnl),
            total_charges=str(report.total_charges),
            total_net_pnl=str(report.total_net_pnl),
            average_win=str(report.average_win) if report.average_win is not None else "NOT AVAILABLE",
            average_loss=str(report.average_loss) if report.average_loss is not None else "NOT AVAILABLE",
            largest_winner=str(report.largest_winner) if report.largest_winner is not None else "NOT AVAILABLE",
            largest_loser=str(report.largest_loser) if report.largest_loser is not None else "NOT AVAILABLE",
            max_drawdown=str(report.max_drawdown),
            profit_factor=str(report.profit_factor) if report.profit_factor is not None else "NOT AVAILABLE",
            data_source=DATA_SOURCE_READ_ONLY,
            error=None,
        )

    def read_completed_bars(
        self, timeframe: str = "1m", *, limit: int = 240, before: str | None = None
    ) -> CompletedBarsSnapshot:
        before_dt: datetime | None = None
        if before:
            try:
                before_dt = datetime.fromisoformat(str(before))
            except ValueError:
                before_dt = None
        res = read_ops_completed_bars(
            timeframe=timeframe,
            limit=limit,
            now=self._now_fn(),
            before=before_dt,
        )
        items = tuple(
            CompletedBarItem(
                timestamp=b.timestamp.isoformat(),
                open=float(b.open),
                high=float(b.high),
                low=float(b.low),
                close=float(b.close),
                volume=int(b.volume or 0),
                source=str(b.source or "UNKNOWN"),
                timeframe=str(b.timeframe),
            )
            for b in res.bars
        )
        states = (
            settlement_provider_from_env().bar_settlement(timeframe, res.bars[0].timestamp, res.bars[-1].timestamp)
            if res.bars else None
        )
        items = annotate_bar_states(items, now=self._now_fn(), known_states=states)
        return CompletedBarsSnapshot(
            symbol=res.symbol,
            timeframe=res.timeframe,
            bars=items,
            source=res.source,
            bar_source=res.bar_source,
            last_bar_at=res.last_bar_at.isoformat() if res.last_bar_at is not None else "NOT AVAILABLE",
            age_seconds=res.age_seconds,
            freshness=res.freshness,
            error=res.error,
        )

    def read_nifty_intelligence(self, *, history_limit: int = 25) -> NiftyIntelligenceSnapshot:
        rep = evaluate_live_nifty_intelligence(
            journal_path=self._journal_path,
            now=self._now_fn(),
            record_history=True,
        )
        hist = tuple(
            AnalysisHistoryItem(
                recorded_at=h.recorded_at,
                candle_timestamp=h.candle_timestamp,
                timeframe=h.timeframe,
                source=h.source,
                freshness=h.freshness,
                last_close=h.last_close,
                bias=h.bias,
                trend=h.trend,
                momentum=h.momentum,
                volatility_pct=h.volatility_pct,
                strategy_assessment=h.strategy_assessment,
                candidate_status=h.candidate_status,
                rejection_reason=h.rejection_reason,
                warnings=h.warnings,
            )
            for h in list_analysis_history(self._journal_path, limit=history_limit)
        )
        return NiftyIntelligenceSnapshot(
            assessed_at=rep.assessed_at,
            available=rep.available,
            source=rep.source,
            freshness_1m=rep.freshness_1m,
            freshness_5m=rep.freshness_5m,
            last_1m_at=rep.last_1m_at,
            last_5m_at=rep.last_5m_at,
            last_close=rep.last_close,
            bias=rep.bias,
            strength=rep.strength,
            trend=rep.trend,
            momentum=rep.momentum,
            momentum_pct=rep.momentum_pct,
            volatility_pct=rep.volatility_pct,
            support=rep.support,
            resistance=rep.resistance,
            vwap=rep.vwap,
            sentiment=rep.sentiment,
            strategy_assessment=rep.strategy_assessment,
            candidate_status=rep.candidate_status,
            rejection_reason=rep.rejection_reason,
            warnings=rep.warnings,
            quality=rep.quality,
            history=hist,
            error=rep.error,
            regime=getattr(rep, "regime", "UNAVAILABLE"),
            regime_display=getattr(rep, "regime_display", "UNCLEAR"),
            session_state=getattr(rep, "session_state", "UNKNOWN"),
            news_sentiment=getattr(rep, "news_sentiment", "UNAVAILABLE"),
            market_derived_sentiment=getattr(rep, "market_derived_sentiment", "UNAVAILABLE"),
            sentiment_source=getattr(rep, "sentiment_source", "UNAVAILABLE"),
            non_executable=True,
            data_quality_status=getattr(rep, "data_quality_status", "UNVERIFIED"),
            no_trade_reason=getattr(rep, "no_trade_reason", "") or rep.rejection_reason,
            historical_context=getattr(rep, "historical_context", "UNAVAILABLE"),
        )

    def read_trade_decision(self) -> TradeDecisionSnapshot:
        now = self._now_fn()
        intel = evaluate_live_nifty_intelligence(journal_path=self._journal_path, now=now, record_history=False)
        dec, hist = run_trade_decision_cycle(
            journal_path=self._journal_path,
            desk_config_path=self.desk_config_path,
            now=now,
            intel=intel,
            record=False,
        )
        qualification = qualify_engine_decision(dec, intel, now=now, desk_config_path=self.desk_config_path)

        def _to_view(r: Any) -> TradeDecisionView:
            return TradeDecisionView(
                decision_id=r.decision_id,
                evaluated_at=r.evaluated_at,
                candle_timestamp_1m=r.candle_timestamp_1m,
                candle_timestamp_5m=r.candle_timestamp_5m,
                market_bias=r.market_bias,
                regime=r.regime,
                setup_classification=r.setup_classification,
                confirmation_status=r.confirmation_status,
                passed_conditions=r.passed_conditions,
                failed_conditions=r.failed_conditions,
                invalidation_conditions=r.invalidation_conditions,
                risk_status=r.risk_status,
                risk_summary=r.risk_summary,
                final_decision=r.final_decision,
                explanation=r.explanation,
                executable_options_ready=r.executable_options_ready,
            )

        return TradeDecisionSnapshot(
            current=_to_view(dec),
            history=tuple(_to_view(h) for h in hist),
            error=None,
            qualification=qualification_view_from_payload(qualification.to_payload()),
        )

    def send_command(self, command: DeskCommand) -> DeskCommandResult:
        action = str(command.action or "").strip().lower()
        if not action:
            return DeskCommandResult(
                accepted=False,
                status="REJECTED",
                message="Command action must not be empty.",
            )

        if action in _FORBIDDEN_ORDER_ACTIONS:
            return DeskCommandResult(
                accepted=False,
                status="REFUSED",
                message=(
                    f"Command '{action}' refused: REAL_EXECUTION_AVAILABLE="
                    f"{REAL_EXECUTION_AVAILABLE}, order_mutation_enabled="
                    f"{order_mutation_enabled()}."
                ),
            )

        if action == "refresh":
            snap = self.read_dashboard()
            self._emit(snap)
            return DeskCommandResult(
                accepted=True,
                status="OK",
                message="Dashboard snapshot refreshed.",
            )

        if action == "validate_risk_draft":
            _cfg, errors = validate_profile_dict(dict(command.payload))
            if errors:
                return DeskCommandResult(
                    accepted=False,
                    status="INVALID_RISK_CONFIG",
                    message=f"Risk validation failed: {'; '.join(errors)}",
                )
            return DeskCommandResult(
                accepted=True,
                status="VALIDATED_NOT_SAVED",
                message=(
                    "Risk draft passed deterministic engine validation "
                    "(read-only: file not overwritten)."
                ),
                data={"environment": _cfg.environment},
            )

        if action == "paper_save_risk_profile":
            if self._paper_app is None:
                return DeskCommandResult(
                    accepted=False,
                    status="ENGINE_UNAVAILABLE",
                    message="No PAPER application service attached.",
                )
            if not isinstance(command.payload, dict) or not command.payload:
                return DeskCommandResult(
                    accepted=False,
                    status="INVALID_RISK_CONFIG",
                    message="Risk profile payload must be a non-empty object.",
                )
            fn = getattr(self._paper_app, "save_risk_profile", None)
            if not callable(fn):
                return DeskCommandResult(
                    accepted=False,
                    status="UNSUPPORTED",
                    message="Attached PAPER service does not support save_risk_profile.",
                )
            try:
                out = fn(dict(command.payload))
            except Exception as exc:  # noqa: BLE001
                return DeskCommandResult(
                    accepted=False,
                    status="REFUSED",
                    message=f"PAPER save_risk_profile refused: {exc}",
                )
            return DeskCommandResult(
                accepted=True,
                status="SAVED_UNCONFIRMED",
                message=(
                    f"Risk profile saved ({out.get('risk_profile_id', 'OK')}). "
                    "Explicit Confirm / Activate Risk Profile is required before START."
                ),
                data=dict(out) if isinstance(out, dict) else {},
            )

        if action in (
            "paper_start",
            "paper_pause",
            "paper_resume",
            "paper_stop",
            "paper_confirm_risk",
        ):
            if self._paper_app is None:
                return DeskCommandResult(
                    accepted=False,
                    status="ENGINE_UNAVAILABLE",
                    message="No PAPER application service attached.",
                )
            method_name = (
                "confirm_risk_profile"
                if action == "paper_confirm_risk"
                else action.split("_", 1)[1]
            )
            fn = getattr(self._paper_app, method_name, None)
            if not callable(fn):
                return DeskCommandResult(
                    accepted=False,
                    status="UNSUPPORTED",
                    message=f"Attached PAPER service does not support {method_name}.",
                )
            try:
                out = fn()
            except Exception as exc:  # noqa: BLE001
                return DeskCommandResult(
                    accepted=False,
                    status="REFUSED",
                    message=f"PAPER {method_name} refused: {exc}",
                )
            return DeskCommandResult(
                accepted=True,
                status="OK",
                message=f"PAPER {method_name} executed.",
                data=dict(out) if isinstance(out, dict) else {},
            )

        return DeskCommandResult(
            accepted=False,
            status="UNSUPPORTED",
            message=f"Command '{action}' is not enabled.",
        )

    def subscribe(
        self, callback: Callable[[DashboardSnapshot], None]
    ) -> Callable[[], None]:
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return _unsubscribe

    def _emit(self, snapshot: DashboardSnapshot) -> None:
        for listener in list(self._listeners):
            listener(snapshot)

    def notify_ui_closing(self) -> None:
        """Disconnect UI listeners only; never stops an external engine or collector."""
        self._ui_closed = True
        self._listeners.clear()
