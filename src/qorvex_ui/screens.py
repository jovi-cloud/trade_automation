"""All 10 institutional workstation screens for QORVEX (PySide6)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.desk_ops.risk_profile import RISK_SETTING_FIELDS
from src.desktop_app.models import (
    CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED,
    CompletedBarsSnapshot,
    DATA_SOURCE_UNAVAILABLE,
    DashboardSnapshot,
    DeskCommand,
    DeskCommandResult,
    JournalTradeRecord,
    NiftyIntelligenceSnapshot,
    OpenPositionSummary,
    OrderRecordView,
    PaperWorkspaceSnapshot,
    PerformanceSnapshot,
    PositionsOrdersSnapshot,
    RiskConfigSnapshot,
    SystemEventItem,
    TradeDecisionSnapshot,
    TradeJournalSnapshot,
)
from src.qorvex_ui.data_adapters import (
    load_analytics_series,
    load_equity_curve_points,
    load_filtered_performance_analytics,
)
from src.qorvex_ui.live_intel_panels import (
    BreakoutIntelPanel,
    LiveIntelDashboardPanel,
    StrategyIntelPanel,
    live_regime_entry,
)
from src.qorvex_ui.theme import QORVEX_COLORS
from src.qorvex_ui.widgets import (
    FinancialBarChart,
    FinancialCandlestickChart,
    FinancialLineChart,
    InstitutionalTable,
    KeyValueMatrix,
    KpiCell,
    QorvexPanel,
    StatusBadge,
    UtilizationMeter,
    badge_palette,
)


def _screen_header(title: str, subtitle: str) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 2)
    lay.setSpacing(10)
    t = QLabel(title)
    t.setObjectName("ScreenTitle")
    s = QLabel(subtitle)
    s.setObjectName("ScreenSubtitle")
    lay.addWidget(t)
    lay.addWidget(s)
    lay.addStretch(1)
    return w


def _v_divider() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.VLine)
    f.setStyleSheet(f"color: {QORVEX_COLORS['border_subtle']};")
    return f


def _safe_float(text: str) -> float | None:
    try:
        cleaned = str(text).replace("₹", "").replace(",", "").strip()
        return float(cleaned)
    except (TypeError, ValueError):
        return None


_ACTIVE_PAPER_SESSION_STATES = frozenset({"RUNNING", "PAUSED", "STOPPING"})
NO_PAPER_SESSION_MESSAGE = "No PAPER session running. Candidate generation is inactive."


def _paper_session_active(paper: PaperWorkspaceSnapshot | None) -> bool:
    return bool(paper is not None and paper.session_state in _ACTIVE_PAPER_SESSION_STATES)


def _risk_budget_label(status: str | None) -> str:
    """Static desk_config budget check; never the runtime session risk confirmation."""
    mapped = {"APPROVED": "PASSED", "REJECTED": "FAILED"}.get(str(status or ""), str(status or "UNAVAILABLE"))
    return f"Risk Budget Check: {mapped}"


def _runtime_risk_label(confirmed: bool | None) -> str:
    if confirmed is None:
        return "Runtime Risk Confirmation: UNKNOWN"
    return f"Runtime Risk Confirmation: {'CONFIRMED' if confirmed else 'NOT CONFIRMED'}"


def _feed_status_text(snap: DashboardSnapshot) -> str:
    return snap.feed_status_display or snap.feed_overall_state


def _feed_kind(snap: DashboardSnapshot) -> str:
    return getattr(snap, "feed_display_kind", "") or snap.feed_overall_state


def _admission_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """M2 admission contract rows: state, why entries are blocked, recovery and evidence age."""
    admission = getattr(snap, "paper_admission", "BLOCKED")
    return [
        ("PAPER Admission", f"{admission} — {getattr(snap, 'paper_admission_reason', 'UNKNOWN')}",
         "OK" if admission == "ALLOWED" else "CRITICAL"),
        ("Feed Health (M2)",
         f"{getattr(snap, 'feed_health_state', 'UNKNOWN')} | recovery "
         f"{getattr(snap, 'feed_recovery_status', 'REQUIRED')} | evidence "
         f"{getattr(snap, 'health_evidence_age', 'UNKNOWN')} ({getattr(snap, 'feed_health_source', 'UNAVAILABLE')})",
         getattr(snap, "feed_health_state", "UNKNOWN")),
    ]


_PILLAR_LABELS = {
    "market_data": "A Market Data",
    "account_data": "B Account Data",
    "risk_profile": "C Risk Profile",
    "broker_authentication": "D Broker Auth",
    "order_execution": "E Order Exec",
    "emergency_stop": "F Emergency Stop",
    "compliance": "G Compliance",
}


def _readiness_kind(status: str) -> str:
    text = str(status or "").upper()
    if text == "READY":
        return "OK"
    if text == "BLOCKED":
        return "CRITICAL"
    if text in {"UNAVAILABLE", "DISCONNECTED"}:
        return "WARN"
    return "WARN"


def _execution_readiness_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """Render engine readiness. Missing or disconnected evidence never reads as READY."""
    engine = str(getattr(snap, "trading_engine_status", "") or "")
    payload = getattr(snap, "execution_readiness", None)
    quote = _quote_freshness_display(snap)
    if "DISCONNECTED" in engine.upper() or not isinstance(payload, dict):
        return [
            ("Readiness Source", "UNAVAILABLE — engine health missing", "WARN"),
            ("A Market Data", "UNAVAILABLE", "WARN"),
            ("B Account Data", "UNAVAILABLE — genuine broker evidence absent", "WARN"),
            ("C Risk Profile", "UNAVAILABLE", "WARN"),
            ("D Broker Auth", "UNAVAILABLE", "WARN"),
            ("E Order Exec", "BLOCKED — execution disabled or unverified", "CRITICAL"),
            ("F Emergency Stop", "UNAVAILABLE", "WARN"),
            ("G Compliance", "UNAVAILABLE", "WARN"),
            ("Exec Ready", "NOT_READY", "CRITICAL"),
            ("Observe", "UNAVAILABLE" if "DISCONNECTED" in engine.upper() else "AVAILABLE", "WARN"),
            ("Quote Fresh", f"{quote} | execution eligibility STALE/UNVERIFIED", "WARN"),
        ]

    rows: list[tuple[str, str, str | None]] = [
        ("Readiness Source", "ENGINE /api/health", "OK"),
    ]
    pillars = payload.get("pillars") if isinstance(payload.get("pillars"), list) else []
    seen = set()
    for item in pillars:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        status = str(item.get("status") or "UNAVAILABLE")
        reason = str(item.get("reason") or "unverified")
        label = _PILLAR_LABELS.get(name, name or "Pillar")
        seen.add(name)
        if status == "READY" and reason in {"", "ok"}:
            text = "READY"
        else:
            text = f"{status} — {reason}"
        rows.append((label, text, _readiness_kind(status)))
    for name, label in _PILLAR_LABELS.items():
        if name not in seen:
            rows.append((label, "UNAVAILABLE — pillar missing", "WARN"))

    ui = payload.get("ui_status") if isinstance(payload.get("ui_status"), dict) else {}
    account_source = str(ui.get("account_data_freshness") or "UNAVAILABLE")
    if "MOCK" in account_source.upper() or "PAPER" in account_source.upper():
        account_source = "UNAVAILABLE — simulated account is not genuine"
    rows.extend(
        [
            ("Account Evidence", account_source, "WARN"),
            ("Funds/Margin", str(ui.get("funds_and_margin") or "UNAVAILABLE"), "WARN"),
            ("Quote Fresh", f"{quote} | gate={ui.get('quote_freshness') or 'NOT_READY'}", "WARN"),
            ("Stop Fresh", str(ui.get("stop_freshness") or "NOT_READY"), "WARN"),
            ("Exec Ready", str(payload.get("overall") or "NOT_READY"), "CRITICAL"),
            ("Observe", "AVAILABLE" if payload.get("observational_analysis_available") is True else "UNAVAILABLE",
             "OK" if payload.get("observational_analysis_available") is True else "WARN"),
        ]
    )
    if str(payload.get("overall") or "") == "READY" and payload.get("execution_ready") is not True:
        rows.append(("Exec Ready Guard", "NOT_READY — overall READY refused without execution_ready", "CRITICAL"))
    account_text = next((text for label, text, _kind in rows if label == "B Account Data"), "UNAVAILABLE")
    obs = getattr(snap, "account_observation", None)
    genuine_obs = isinstance(obs, dict) and obs.get("genuine") is True and obs.get("figures_display") == "GENUINE"
    if genuine_obs:
        rows.append(("Genuine Account", f"GENUINE {obs.get('identity_masked') or 'UNAVAILABLE'}", "OK"))
    elif not str(account_text).startswith("READY"):
        rows.append(("Genuine Account", "UNAVAILABLE", "WARN"))
    as_of = str(payload.get("as_of") or "")
    if as_of:
        rows.append(("Readiness As Of", as_of, None))
    rows.extend(_m9_execution_rows(snap))
    rows.extend(_m10_readiness_rows(snap))
    rows.extend(_m11_execution_rows(snap))
    return rows


def _m9_execution_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """M9 execution infrastructure. Missing evidence never reads as executable."""
    payload = getattr(snap, "m9_execution", None)
    if not isinstance(payload, dict):
        return [
            ("M9 Adapter", "UNAVAILABLE — disabled adapter view missing", "WARN"),
            ("M9 Execution", "DISABLED", "CRITICAL"),
            ("M9 Blockers", "engine m9_execution payload missing", "CRITICAL"),
        ]
    blockers = payload.get("blockers") if isinstance(payload.get("blockers"), list) else []
    blocker_text = "; ".join(str(b) for b in blockers) if blockers else "none_reported"
    mutation = "DISABLED" if payload.get("execution_disabled") is True else "UNVERIFIED"
    return [
        ("M9 Adapter", str(payload.get("adapter") or "DISABLED_ZERODHA"), "CRITICAL"),
        ("M9 Execution", mutation, "CRITICAL"),
        ("M9 Network Mutation", "NONE TRANSMITTED" if payload.get("network_mutation_transmitted") is False else "UNVERIFIED", "CRITICAL"),
        ("M9 Blockers", blocker_text, "CRITICAL"),
        ("M9 Emergency", "LOCAL FLAG IS NOT BROKER CANCEL PROOF", "CRITICAL"),
        ("M9 Compliance", "NOT_READY — software checks are not a legal opinion", "WARN"),
        ("M9 Signal Path", "STRATEGY SIGNAL NEVER BECOMES AN ORDER", "OK"),
    ]


def _m10_readiness_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """M10 production readiness. Missing evidence never reads as executable."""
    payload = getattr(snap, "m10_readiness", None)
    if not isinstance(payload, dict):
        return [
            ("M10 Analysis", "AVAILABLE", "OK"),
            ("M10 Account", "UNAVAILABLE", "WARN"),
            ("M10 Infrastructure", "IMPLEMENTED — runtime view missing", "WARN"),
            ("M10 Execution Readiness", "INCOMPLETE", "CRITICAL"),
            ("M10 Execution", "DISABLED", "CRITICAL"),
        ]
    states = payload.get("states") if isinstance(payload.get("states"), dict) else {}
    blockers = payload.get("blockers") if isinstance(payload.get("blockers"), list) else []
    return [
        ("M10 Analysis", "AVAILABLE" if payload.get("analysis_available") is True else "UNAVAILABLE", "OK"),
        ("M10 Account", "AVAILABLE" if payload.get("account_available") is True else "UNAVAILABLE", "WARN"),
        ("M10 Infrastructure", "IMPLEMENTED" if payload.get("execution_infrastructure_implemented") is True else "UNAVAILABLE", "WARN"),
        ("M10 Broker", str(states.get("broker_connection") or "UNAVAILABLE"), "WARN"),
        ("M10 Account Freshness", str(states.get("account_freshness") or "UNAVAILABLE"), "WARN"),
        ("M10 Market Freshness", str(states.get("market_data_freshness") or "NOT_READY"), "WARN"),
        ("M10 Static IP", str(states.get("static_ip_readiness") or "NOT_CONFIGURED") + " — not verified", "CRITICAL"),
        ("M10 Session", str(states.get("session_validity") or "UNVERIFIED"), "WARN"),
        ("M10 Risk Profile", str(states.get("risk_profile") or "NOT_READY"), "WARN"),
        ("M10 Runtime Risk", str(states.get("runtime_risk_confirmation") or "NOT_CONFIRMED"), "CRITICAL"),
        ("M10 Compliance", "NOT_READY — software checks are not a legal opinion", "WARN"),
        ("M10 Broker RMS", str(states.get("broker_rms") or "UNVERIFIED"), "CRITICAL"),
        ("M10 OPS", str(states.get("ops_monitoring") or "UNVERIFIED"), "WARN"),
        ("M10 Adapter", str(states.get("execution_adapter_state") or "DISABLED"), "CRITICAL"),
        ("M10 Live Execution", str(states.get("live_execution") or "UNAVAILABLE"), "CRITICAL"),
        ("M10 Reconciliation", str(states.get("order_reconciliation") or "UNVERIFIED"), "WARN"),
        ("M10 Emergency", str(states.get("emergency_stop") or "ACTIVE_OR_UNVERIFIED"), "CRITICAL"),
        ("M10 Execution Readiness", "INCOMPLETE", "CRITICAL"),
        ("M10 Execution", "DISABLED", "CRITICAL"),
        ("M10 Blockers", "; ".join(str(b) for b in blockers) if blockers else "none_reported", "CRITICAL"),
        ("M10 Live Pilot", "NOT AUTHORIZED — live execution remains disabled", "CRITICAL"),
    ]


def _m11_dashboard_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    payload = getattr(snap, "m11_execution", None)
    if not isinstance(payload, dict):
        return [
            ("M11 Broker", "UNAVAILABLE", "WARN"),
            ("M11 Exec Ready", "NOT_READY", "CRITICAL"),
            ("M11 Emergency", "UNVERIFIED", "CRITICAL"),
        ]
    monitoring = payload.get("monitoring") if isinstance(payload.get("monitoring"), dict) else {}
    states = payload.get("states") if isinstance(payload.get("states"), dict) else {}
    return [
        ("M11 Broker", str(monitoring.get("broker_connection") or "UNAVAILABLE"), "WARN"),
        ("M11 Account", str(monitoring.get("account_freshness") or "UNAVAILABLE"), "WARN"),
        ("M11 Exec Ready", "NOT_READY", "CRITICAL"),
        ("M11 Risk", "RUNTIME CONFIRMATION FALSE", "CRITICAL"),
        ("M11 Emergency", str(states.get("emergency_stop") or monitoring.get("emergency_stop") or "UNVERIFIED"), "CRITICAL"),
    ]


def _m11_positions_rows(dash: DashboardSnapshot | None) -> list[tuple[str, str, str | None]]:
    if dash is None:
        return [
            ("M11 Orders", "UNAVAILABLE", "WARN"),
            ("M11 Reconciliation", "UNVERIFIED", "WARN"),
            ("M11 Execution", "DISABLED", "CRITICAL"),
        ]
    payload = getattr(dash, "m11_execution", None)
    if not isinstance(payload, dict):
        return [
            ("M11 Orders", "UNAVAILABLE — payload missing", "WARN"),
            ("M11 Reconciliation", "UNVERIFIED", "WARN"),
            ("M11 Execution", "DISABLED", "CRITICAL"),
        ]
    monitoring = payload.get("monitoring") if isinstance(payload.get("monitoring"), dict) else {}

    def _count_text(value: object) -> str:
        if value in (None, ""):
            return "UNAVAILABLE"
        return str(value)

    return [
        ("M11 Open Orders", _count_text(monitoring.get("open_orders")), "WARN"),
        ("M11 Positions", _count_text(monitoring.get("positions")), "WARN"),
        ("M11 Reconciliation", str(monitoring.get("reconciliation_status") or "UNVERIFIED"), "WARN"),
        ("M11 Execution", "DISABLED", "CRITICAL"),
    ]


def _m11_execution_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """M11 execution infrastructure. Missing evidence never reads as executable."""
    payload = getattr(snap, "m11_execution", None)
    if not isinstance(payload, dict):
        return [
            ("M11 Auth", "UNAVAILABLE — execution-auth view missing", "WARN"),
            ("M11 Static IP", "NOT_CONFIGURED", "CRITICAL"),
            ("M11 Adapter", "MUTATION_DISABLED", "CRITICAL"),
            ("M11 Execution", "DISABLED", "CRITICAL"),
        ]
    states = payload.get("states") if isinstance(payload.get("states"), dict) else {}
    auth = payload.get("auth") if isinstance(payload.get("auth"), dict) else {}
    static_ip = payload.get("static_ip") if isinstance(payload.get("static_ip"), dict) else {}
    monitoring = payload.get("monitoring") if isinstance(payload.get("monitoring"), dict) else {}
    blockers = payload.get("blockers") if isinstance(payload.get("blockers"), list) else []
    ip_state = str(states.get("static_ip") or static_ip.get("state") or "NOT_CONFIGURED")
    if static_ip.get("verified") is True and ip_state != "VERIFIED":
        ip_state = "CONFIGURED_UNVERIFIED"
    return [
        ("M11 Auth", str(states.get("execution_auth") or auth.get("execution_auth_state") or "AUTH_DISABLED"), "CRITICAL"),
        ("M11 Auth Connection", str(auth.get("connection_state") or "DISCONNECTED"), "WARN"),
        ("M11 Account Freshness", str(monitoring.get("account_freshness") or "UNAVAILABLE"), "WARN"),
        ("M11 Static IP", ip_state, "CRITICAL"),
        ("M11 Whitelist", str(states.get("whitelist") or ip_state), "CRITICAL"),
        ("M11 Adapter", str(states.get("adapter") or "MUTATION_DISABLED"), "CRITICAL"),
        ("M11 Reconciliation", str(states.get("reconciliation") or "UNVERIFIED"), "WARN"),
        ("M11 Emergency", str(states.get("emergency_stop") or "UNVERIFIED"), "CRITICAL"),
        ("M11 Execution Readiness", "NOT_READY", "CRITICAL"),
        ("M11 Execution", "DISABLED", "CRITICAL"),
        ("M11 Network Mutation", "NONE TRANSMITTED" if payload.get("mutation_network_transmitted") is False else "UNVERIFIED", "CRITICAL"),
        ("M11 Blockers", "; ".join(str(b) for b in blockers) if blockers else "none_reported", "CRITICAL"),
        ("M11 Options", "UNAVAILABLE — NFO deferred", "WARN"),
    ]


def _account_overview_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """Genuine account figures only. Mock/PAPER/stale/missing evidence stay UNAVAILABLE."""
    engine = str(getattr(snap, "trading_engine_status", "") or "")
    obs = getattr(snap, "account_observation", None)
    if "DISCONNECTED" in engine.upper() or not isinstance(obs, dict):
        return [
            ("Account Identity", "UNAVAILABLE", "WARN"),
            ("Account Funds", "UNAVAILABLE", "WARN"),
            ("Account Margin", "UNAVAILABLE", "WARN"),
            ("Account Positions", "UNAVAILABLE", "WARN"),
            ("Account Orders", "UNAVAILABLE", "WARN"),
            ("Account P&L", "UNAVAILABLE", "WARN"),
            ("Account Freshness", "UNAVAILABLE", "WARN"),
            ("Account Recon", "UNVERIFIED", "WARN"),
        ]
    source = str(obs.get("source") or "")
    genuine = obs.get("genuine") is True and obs.get("figures_display") == "GENUINE" and source == "KITE_READ_ONLY"
    if not genuine:
        reason = str(obs.get("reason") or "broker_account_unavailable")
        freshness = str(obs.get("freshness") or "UNAVAILABLE")
        return [
            ("Account Identity", "UNAVAILABLE", "WARN"),
            ("Account Funds", "UNAVAILABLE — mock/PAPER/missing evidence is not genuine", "WARN"),
            ("Account Margin", "UNAVAILABLE", "WARN"),
            ("Account Positions", "UNAVAILABLE", "WARN"),
            ("Account Orders", "UNAVAILABLE", "WARN"),
            ("Account P&L", "UNAVAILABLE", "WARN"),
            ("Account Freshness", f"{freshness} — {reason}", "WARN"),
            ("Account Recon", "UNVERIFIED", "WARN"),
        ]
    positions = obs.get("positions") if isinstance(obs.get("positions"), list) else []
    orders = obs.get("open_orders") if isinstance(obs.get("open_orders"), list) else []
    recon = obs.get("reconciliation") if isinstance(obs.get("reconciliation"), dict) else {}
    return [
        ("Account Identity", str(obs.get("identity_masked") or "UNAVAILABLE"), "OK"),
        ("Account Funds", str(obs.get("available_funds") or "UNAVAILABLE"), "OK"),
        ("Account Margin", f"avail={obs.get('available_margin')} used={obs.get('used_margin')}", "OK"),
        ("Account Positions", str(len(positions)), None),
        ("Account Orders", str(len(orders)), None),
        ("Account P&L", f"R={obs.get('realised_pnl')} U={obs.get('unrealised_pnl')}", None),
        ("Account Freshness", f"{obs.get('freshness')} @ {obs.get('observed_at')}", "OK"),
        ("Account Recon", str(recon.get("status") or "UNVERIFIED"), "OK" if recon.get("status") == "CLEAN" else "WARN"),
    ]


def _unified_health_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    unified = getattr(snap, "unified_health", None)
    if not isinstance(unified, dict):
        return [
            ("Unified Account", "UNAVAILABLE", "WARN"),
            ("Unified Market", "UNAVAILABLE", "WARN"),
            ("Unified Historical", "UNAVAILABLE", "WARN"),
        ]
    account = unified.get("account") if isinstance(unified.get("account"), dict) else {}
    market = unified.get("market") if isinstance(unified.get("market"), dict) else {}
    hist = unified.get("historical_research") if isinstance(unified.get("historical_research"), dict) else {}
    return [
        ("Unified Account", f"{account.get('status') or 'UNAVAILABLE'} | {account.get('reason') or 'unverified'}", "WARN"),
        ("Unified Market", f"{market.get('source') or 'UNAVAILABLE'} | {market.get('freshness_5m') or 'UNAVAILABLE'} | {market.get('session_state') or 'UNKNOWN'}", "WARN"),
        ("Unified Historical", f"{hist.get('provenance') or 'UNAVAILABLE'} | live_merge={hist.get('used_in_live_intelligence')}", None),
    ]


_SUMMARY_LABELS = ("Readiness Source", "A Market Data", "B Account Data", "Exec Ready", "Observe")


def _execution_readiness_summary_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """Compact dashboard/workspace summary; full pillar reasons stay on System Health."""
    return [row for row in _execution_readiness_rows(snap) if row[0] in _SUMMARY_LABELS]


def _execution_readiness_compact_rows(snap: DashboardSnapshot) -> list[tuple[str, str, str | None]]:
    """Two-row workspace summary so the existing risk panel does not overflow."""
    keep = {"Exec Ready", "Observe"}
    return [row for row in _execution_readiness_rows(snap) if row[0] in keep]


def _quality_kind(snap: DashboardSnapshot) -> str | None:
    detail = snap.data_quality_detail or ""
    if detail.startswith("DATA_QUALITY_DEGRADED"):
        return "WARN"
    if detail.startswith("OK"):
        return "OK"
    return None


TELEMETRY_NA = "N/A"
_ISSUE_ROWS = (
    ("Issue: Duplicate", "duplicate_tick"),
    ("Issue: Late Tick", "late_tick"),
    ("Issue: Out-of-Order", "out_of_order_timestamp"),
    ("Issue: Invalid Tick", "invalid_tick"),
    ("Issue: Missing Exch TS", "missing_exchange_timestamp"),
    ("Issue: Volume Regress", "volume_regression"),
    ("Issue: Stale Feed", "stale_feed"),
    ("Issue: Conn Interrupt", "connection_interrupted"),
)


def _tv(value: object) -> str:
    """Telemetry cell text: None is N/A, never zero."""
    if value is None:
        return TELEMETRY_NA
    if isinstance(value, bool):
        return "YES" if value else "NO"
    return str(value)


def _tv_pair(a: object, b: object) -> str:
    return f"{_tv(a)} / {_tv(b)}"


def _nonzero_kind(value: int | None, kind: str = "AMBER") -> str | None:
    if value is None:
        return None
    return kind if value > 0 else "OK"


def _telemetry_market_rows(t) -> list[tuple[str, str, str | None]]:
    if t is None:
        keys = (
            "Ticks Accepted / Valid", "Duplicate Ticks", "Rejected (Genuine/All)", "Dropped Ticks",
            "Late Ticks (1m / 5m)", "Disconnect / Reconnect", "Issue Breakdown", "Recon / Sweep Runs",
            "Last Sweep", "Gaps (1m / 5m)", "Bars Inserted 1m/5m", "Bars Upgraded 1m/5m",
            "Bars Skipped 1m/5m", "Bars Failed 1m/5m", "Hist API Tot/OK/Fail",
        )
        return [(k, TELEMETRY_NA, None) for k in keys]
    if t.issue_counts is None:
        issues = TELEMETRY_NA
    elif not t.issue_counts:
        issues = "NONE"
    else:
        issues = ", ".join(f"{code}={n}" for code, n in t.issue_counts)
    if t.last_sweep_at is None and t.last_sweep_outcome is None:
        last_sweep = TELEMETRY_NA
    else:
        last_sweep = f"{_tv(t.last_sweep_at)} | {_tv(t.last_sweep_outcome)}"
    failed_bars = None if (t.bars_failed_1m is None and t.bars_failed_5m is None) else (
        (t.bars_failed_1m or 0) + (t.bars_failed_5m or 0)
    )
    rejected_kind = _nonzero_kind(t.genuine_rejected_ticks if t.genuine_rejected_ticks is not None else t.rejected_ticks)
    return [
        ("Ticks Accepted / Valid", _tv_pair(t.accepted_ticks, t.validated_ticks), None),
        ("Duplicate Ticks", _tv(t.duplicate_ticks), None),
        ("Rejected (Genuine/All)", _tv_pair(t.genuine_rejected_ticks, t.rejected_ticks), rejected_kind),
        ("Dropped Ticks", _tv(t.dropped_ticks), _nonzero_kind(t.dropped_ticks)),
        ("Late Ticks (1m / 5m)", f"{_tv(t.late_ticks)} ({_tv_pair(t.late_ticks_1m, t.late_ticks_5m)})",
         _nonzero_kind(t.late_ticks)),
        ("Disconnect / Reconnect", _tv_pair(t.disconnect_count, t.reconnect_attempts), _nonzero_kind(t.disconnect_count)),
        ("Issue Breakdown", issues, None),
        ("Recon / Sweep Runs", _tv_pair(t.reconcile_runs, t.sweep_runs), None),
        ("Last Sweep", last_sweep, None),
        ("Gaps (1m / 5m)", _tv_pair(t.gaps_detected_1m, t.gaps_detected_5m), None),
        ("Bars Inserted 1m/5m", _tv_pair(t.bars_inserted_1m, t.bars_inserted_5m), None),
        ("Bars Upgraded 1m/5m", _tv_pair(t.bars_upgraded_1m, t.bars_upgraded_5m), None),
        ("Bars Skipped 1m/5m", _tv_pair(t.bars_skipped_1m, t.bars_skipped_5m), None),
        ("Bars Failed 1m/5m", _tv_pair(t.bars_failed_1m, t.bars_failed_5m), _nonzero_kind(failed_bars, "CRITICAL")),
        ("Hist API Tot/OK/Fail",
         f"{_tv(t.historical_api_calls_total)} / {_tv(t.historical_api_calls_succeeded)} / {_tv(t.historical_api_calls_failed)}",
         _nonzero_kind(t.historical_api_calls_failed)),
    ]


def _telemetry_infra_rows(t) -> list[tuple[str, str, str | None]]:
    if t is None:
        keys = (
            "Candles Persisted", "Candles Unpersisted", "Pending / Max Pending", "Capacity Exhausted",
            "Overflow Events", "Backpressure", "Backpressure Ep / Rec", "Rejected Enqueues",
        )
        return [(k, TELEMETRY_NA, None) for k in keys]
    if t.backpressure_active is None:
        bp_text, bp_kind = TELEMETRY_NA, None
    else:
        bp_text, bp_kind = ("ACTIVE", "CRITICAL") if t.backpressure_active else ("INACTIVE", "OK")
    cap_kind = None if t.capacity_exhausted is None else ("CRITICAL" if t.capacity_exhausted else "OK")
    return [
        ("Candles Persisted", _tv(t.persisted_candles), None),
        ("Candles Unpersisted", _tv(t.unpersisted_candles), _nonzero_kind(t.unpersisted_candles)),
        ("Pending / Max Pending", _tv_pair(t.pending_timestamp_count, t.max_pending_candles), None),
        ("Capacity Exhausted", _tv(t.capacity_exhausted), cap_kind),
        ("Overflow Events", _tv(t.overflow_events), _nonzero_kind(t.overflow_events, "CRITICAL")),
        ("Backpressure", bp_text, bp_kind),
        ("Backpressure Ep / Rec", _tv_pair(t.backpressure_episodes, t.backpressure_recoveries), None),
        ("Rejected Enqueues", f"Candle {_tv(t.rejected_candle_enqueues)} | Worker {_tv(t.rejected_enqueues)}",
         _nonzero_kind(t.rejected_candle_enqueues)),
    ]


def _telemetry_diag_rows(t) -> list[tuple[str, str, str | None]]:
    issues = dict(t.issue_counts) if (t is not None and t.issue_counts is not None) else None
    rows: list[tuple[str, str, str | None]] = []
    for label, code in _ISSUE_ROWS:
        if issues is None:
            rows.append((label, TELEMETRY_NA, None))
        else:
            n = issues.get(code, 0)
            rows.append((label, str(n), None if code == "duplicate_tick" else _nonzero_kind(n)))
    if t is None or t.degraded_subsystems is None:
        rows.append(("Degraded Subsystems", TELEMETRY_NA, None))
    elif t.degraded_subsystems:
        rows.append(("Degraded Subsystems", ", ".join(t.degraded_subsystems), "AMBER"))
    else:
        rows.append(("Degraded Subsystems", "NONE", "OK"))
    clock = t.clock_diagnostics if t is not None else CLOCK_DIAGNOSTICS_NOT_INSTRUMENTED
    rows.append(("Clock / Timestamp", clock, None))
    return rows


_QUALIFICATION_KINDS = {"QUALIFIED": "OK", "WAIT": "WARN", "POTENTIAL": "AMBER", "NO_OPPORTUNITY": None}


def _qualification_entry(decision: TradeDecisionSnapshot | None) -> tuple[str, str, str | None]:
    q = getattr(decision, "qualification", None)
    if q is None:
        return ("Qualification", "NOT REPORTED (engine predates F1)", "UNAVAILABLE")
    detail = q.reasons[0] if q.reasons else "all gates passed"
    canonical = getattr(q, "canonical", "")
    if canonical:
        detail += f"; {canonical}"
    return ("Qualification", f"{q.outcome} — {detail} (not an order)", _QUALIFICATION_KINDS.get(q.outcome, "UNAVAILABLE"))


_HISTORICAL_LABEL_KINDS = {"VALIDATED": "OK", "EXPLORATORY": "AMBER", "UNAVAILABLE": "UNAVAILABLE"}


def _historical_evidence_entry(decision: TradeDecisionSnapshot | None) -> tuple[str, str, str | None]:
    """Historical evidence context reported by the engine; display only, never a decision."""
    q = getattr(decision, "qualification", None)
    if q is None:
        return ("Historical Evidence", "UNAVAILABLE (not reported by engine)", "UNAVAILABLE")
    label = getattr(q, "historical_label", "UNAVAILABLE") or "UNAVAILABLE"
    gate = getattr(q, "historical_gate", "NOT_REPORTED") or "NOT_REPORTED"
    status = getattr(q, "historical_status", "UNAVAILABLE") or "UNAVAILABLE"
    summary = getattr(q, "historical_summary", "") or ""
    provenance = getattr(q, "historical_provenance", "") or ""
    text = f"{label} — gate {gate}, status {status}"
    if summary:
        text += f" | {summary}"
    if provenance:
        text += f" | {provenance}"
    kind = "ERROR" if status == "ERROR" else ("WARN" if status in ("STALE", "INCOMPATIBLE") else
                                              _HISTORICAL_LABEL_KINDS.get(label, "UNAVAILABLE"))
    return ("Historical Evidence", text, kind)


def _provisional_plan_entry(decision: TradeDecisionSnapshot | None) -> tuple[str, str, str | None]:
    q = getattr(decision, "qualification", None)
    plan = dict(q.plan) if q is not None else {}
    if not plan:
        return ("Provisional Plan", "NONE", None)
    return (
        "Provisional Plan",
        f"{plan.get('label', 'PROVISIONAL')} {plan.get('direction', '')} E:{plan.get('entry')} "
        f"SL:{plan.get('stop')} T:{plan.get('target')}",
        "AMBER",
    )


def _latest_historical_qualified(decision: TradeDecisionSnapshot | None) -> str:
    """Summarize the latest persisted QUALIFIED decision separately from current state."""
    if decision is None:
        return "UNAVAILABLE"
    for h in decision.history:
        if h.final_decision == "QUALIFIED":
            if h.decision_id == decision.current.decision_id:
                return f"CURRENT @ {h.candle_timestamp_5m}"
            return f"HIST QUALIFIED @ {h.candle_timestamp_5m}"
    return f"NONE ({len(decision.history)} saved)"


def _classify_data_freshness(snap: DashboardSnapshot) -> tuple[str, str]:
    """Return independent (FRESH/DELAYED/STALE/UNKNOWN, badge_kind) from tick age."""
    raw = str(getattr(snap, "tick_age_display", "") or "").strip()
    if raw.endswith("s"):
        try:
            age = float(raw[:-1])
        except ValueError:
            return "UNKNOWN", "NEUTRAL"
        if age <= 15.0:
            return "FRESH", "OK"
        if age <= 60.0:
            return "DELAYED", "WARN"
        is_closed = "CLOSED" in str(getattr(snap, "market_session_status", "") or "")
        return "STALE", ("WARN" if is_closed else "ERROR")
    return "UNKNOWN", "NEUTRAL"


def _quote_freshness_display(snap: DashboardSnapshot) -> str:
    """Lead with tick-age freshness so collector 'OK (forming …)' cannot look execution-ready."""
    tick_fresh, _kind = _classify_data_freshness(snap)
    collector = str(getattr(snap, "candle_freshness_status", "UNKNOWN") or "UNKNOWN")
    parts = [tick_fresh]
    if "CLOSED" in str(getattr(snap, "market_session_status", "") or "").upper():
        parts.append("market closed")
    if collector and collector not in parts:
        parts.append(f"collector={collector}")
    return " | ".join(parts)


def _exec_eligibility_text(
    snap: DashboardSnapshot,
    *,
    engine_freshness: str | None = None,
) -> str:
    """Execution eligibility never reports READY from collector candle-builder OK."""
    tick_fresh, _kind = _classify_data_freshness(snap)
    session_closed = "CLOSED" in str(getattr(snap, "market_session_status", "") or "").upper()
    collector_stale = "STALE" in str(getattr(snap, "candle_freshness_status", "") or "").upper()
    engine_state = str(engine_freshness or "").upper()
    engine_stale = bool(engine_state) and engine_state != "FRESH"
    latest_missing = str(getattr(snap, "latest_1m_timestamp", "") or "") in {
        "",
        "NOT AVAILABLE",
        "UNKNOWN",
        "NONE",
    }
    if session_closed or tick_fresh == "STALE" or collector_stale or engine_stale or latest_missing:
        return "REJECTED — STALE or unverified market evidence"
    return "NOT READY — execution eligibility unverified"


class DashboardScreen(QWidget):
    """Screen 1: Multi-Panel Quantitative Trading Terminal (4-band workstation layout)."""

    def __init__(
        self,
        project_root: Path,
        on_drilldown: Callable[[str, dict[str, str]], None] | None = None,
        read_bars_fn: Callable[[str], CompletedBarsSnapshot] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._project_root = project_root
        self._on_drilldown = on_drilldown
        self._read_bars_fn = read_bars_fn
        self._timeframe = "1m"
        self._last_snap: DashboardSnapshot | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)

        # Band 1: Compact Top Telemetry Strip (Spot | Bias/Candles | Session P&L | Risk/Trades | Supervisor/DB)
        kpi_strip = QFrame()
        kpi_strip.setObjectName("KpiStrip")
        kpi_strip.setMaximumHeight(50)
        k_lay = QHBoxLayout(kpi_strip)
        k_lay.setContentsMargins(4, 2, 4, 2)
        k_lay.setSpacing(2)

        self.kpi_spot = KpiCell("NIFTY 50 SPOT")
        self.kpi_tick = KpiCell("TICK AGE / COUNT")
        self.kpi_candles = KpiCell("MARKET BIAS / BARS")
        self.kpi_pnl = KpiCell("SESSION P&L")
        self.kpi_trades = KpiCell("TRADES / LIMIT")
        self.kpi_sup = KpiCell("SUPERVISOR / DB")
        for idx, cell in enumerate(
            (self.kpi_spot, self.kpi_tick, self.kpi_candles, self.kpi_pnl, self.kpi_trades, self.kpi_sup)
        ):
            if idx > 0:
                k_lay.addWidget(_v_divider())
            k_lay.addWidget(cell, 1)
        lay.addWidget(kpi_strip)

        # Vertical Master Splitter across Bands 2, 3, 4
        v_master = QSplitter(Qt.Orientation.Vertical)
        v_master.setHandleWidth(3)

        # Band 2: Market Intelligence Row (NIFTY Market Chart [55%] | Market Intelligence & Depth [45%])
        band2_split = QSplitter(Qt.Orientation.Horizontal)
        band2_split.setHandleWidth(3)

        self.chart_panel = QorvexPanel("NIFTY MARKET CHART", DATA_SOURCE_UNAVAILABLE)
        self.btn_1m = QPushButton("1m")
        self.btn_5m = QPushButton("5m")
        for btn, tf in ((self.btn_1m, "1m"), (self.btn_5m, "5m")):
            btn.setObjectName("PrimaryGoldBtn" if tf == "1m" else "GhostBtn")
            btn.setFixedHeight(20)
            btn.clicked.connect(lambda _c=False, t=tf: self._set_timeframe(t))
        self.btn_fit_chart = QPushButton("Fit")
        self.btn_fit_chart.setObjectName("GhostBtn")
        self.btn_fit_chart.setFixedHeight(20)
        self.lbl_candle_meta = QLabel("1m: --  |  5m: --")
        self.lbl_candle_meta.setObjectName("MonoValue")
        self.chart_panel.header_layout.insertWidget(1, self.btn_1m)
        self.chart_panel.header_layout.insertWidget(2, self.btn_5m)
        self.chart_panel.header_layout.insertWidget(3, self.btn_fit_chart)
        self.chart_panel.header_layout.insertWidget(4, self.lbl_candle_meta)
        self.price_chart = FinancialCandlestickChart(
            "NO LIVE OR HISTORICAL NIFTY BARS LOADED  •  Awaiting completed_bars / collector feed",
            load_older_fn=self._load_older_bars,
        )
        self.btn_fit_chart.clicked.connect(self.price_chart.fit_view)
        self.chart_panel.body_layout.addWidget(self.price_chart, 1)
        band2_split.addWidget(self.chart_panel)

        # Right side of Band 2: Market Intelligence + Order Flow/Depth
        mi_split = QSplitter(Qt.Orientation.Vertical)
        mi_split.setHandleWidth(3)

        self.mi_panel = QorvexPanel("MARKET INTELLIGENCE  •  SENTIMENT & SIGNALS", DATA_SOURCE_UNAVAILABLE)
        self.btn_mi_details = QPushButton("Details →")
        self.btn_mi_details.setObjectName("GhostBtn")
        self.btn_mi_details.setFixedHeight(20)
        self.btn_mi_details.clicked.connect(lambda: self._emit_drilldown("Market Intelligence", {}))
        self.mi_panel.header_layout.insertWidget(1, self.btn_mi_details)
        self.mi_matrix = KeyValueMatrix(columns=2)
        self.mi_panel.body_layout.addWidget(self.mi_matrix)
        self.lbl_mi_rationale = QLabel("Rationale: --")
        self.lbl_mi_rationale.setObjectName("MonoValue")
        self.lbl_mi_rationale.setWordWrap(True)
        self.mi_panel.body_layout.addWidget(self.lbl_mi_rationale)
        mi_split.addWidget(self.mi_panel)

        self.depth_panel = QorvexPanel("MARKET DEPTH / ORDER-FLOW & IV", DATA_SOURCE_UNAVAILABLE)
        self.depth_matrix = KeyValueMatrix(columns=2)
        self.depth_panel.body_layout.addWidget(self.depth_matrix)
        mi_split.addWidget(self.depth_panel)
        self.live_intel_panel = LiveIntelDashboardPanel()
        mi_split.addWidget(self.live_intel_panel)
        mi_split.setSizes([145, 110, 150])
        band2_split.addWidget(mi_split)
        band2_split.setSizes([760, 610])
        v_master.addWidget(band2_split)

        # Band 3: Quantitative Analytics Row (Equity Curve | Risk & Drawdown | Trade Analytics & System Health)
        band3_split = QSplitter(Qt.Orientation.Horizontal)
        band3_split.setHandleWidth(3)

        self.equity_panel = QorvexPanel("EQUITY CURVE (PAPER)", "READ_ONLY_LOCAL")
        self.btn_fit_eq = QPushButton("Fit")
        self.btn_fit_eq.setObjectName("GhostBtn")
        self.btn_fit_eq.setFixedHeight(20)
        self.equity_chart = FinancialLineChart("NO CLOSED PAPER TRADES YET", show_zero_line=True)
        self.btn_fit_eq.clicked.connect(self.equity_chart.fit_view)
        self.equity_panel.header_layout.insertWidget(1, self.btn_fit_eq)
        self.equity_panel.body_layout.addWidget(self.equity_chart, 1)
        band3_split.addWidget(self.equity_panel)

        self.risk_panel = QorvexPanel("RISK & DRAWDOWN", "READ_ONLY_LOCAL")
        self.btn_risk_details = QPushButton("Risk Config →")
        self.btn_risk_details.setObjectName("GhostBtn")
        self.btn_risk_details.setFixedHeight(20)
        self.btn_risk_details.clicked.connect(lambda: self._emit_drilldown("Risk & Configuration", {}))
        self.risk_panel.header_layout.insertWidget(1, self.btn_risk_details)
        self.meter_exposure = UtilizationMeter("Exposure vs Max Limit")
        self.meter_loss = UtilizationMeter("Daily Loss vs Ceiling")
        self.meter_trades = UtilizationMeter("Trades Today vs Limit")
        self.lbl_dd_meta = QLabel("MaxDD: --  |  Risk Profile: --")
        self.lbl_dd_meta.setObjectName("MonoValue")
        self.risk_panel.body_layout.addWidget(self.meter_exposure)
        self.risk_panel.body_layout.addWidget(self.meter_loss)
        self.risk_panel.body_layout.addWidget(self.meter_trades)
        self.risk_panel.body_layout.addWidget(self.lbl_dd_meta)
        band3_split.addWidget(self.risk_panel)

        self.analytics_panel = QorvexPanel("TRADE ANALYTICS & SYSTEM HEALTH", "READ_ONLY_LOCAL")
        self.analytics_matrix = KeyValueMatrix(columns=1)
        self.analytics_panel.body_layout.addWidget(self.analytics_matrix)
        band3_split.addWidget(self.analytics_panel)

        band3_split.setSizes([460, 420, 490])
        v_master.addWidget(band3_split)

        # Band 4: Full-Width Trading Activity Workspace (Positions | Signals | Trade History | Operational Events)
        blotter_wrap = QWidget()
        bw_lay = QVBoxLayout(blotter_wrap)
        bw_lay.setContentsMargins(0, 0, 0, 0)
        bw_lay.setSpacing(3)

        b_bar = QHBoxLayout()
        b_bar.setContentsMargins(2, 0, 2, 0)
        b_bar.setSpacing(6)
        self.blotter_filter = QLineEdit()
        self.blotter_filter.setPlaceholderText("Filter active blotter (symbol, status, message)...")
        self.blotter_filter.setFixedHeight(22)
        self.blotter_filter.setMaximumWidth(300)
        self.blotter_filter.textChanged.connect(self._apply_blotter_filter)
        self.btn_blotter_clear = QPushButton("×")
        self.btn_blotter_clear.setObjectName("GhostBtn")
        self.btn_blotter_clear.setFixedSize(22, 22)
        self.btn_blotter_clear.clicked.connect(self.blotter_filter.clear)
        self.lbl_blotter_detail = QLabel("Blotter: Click any row to inspect or drill down.")
        self.lbl_blotter_detail.setObjectName("MonoValue")
        b_bar.addWidget(self.blotter_filter)
        b_bar.addWidget(self.btn_blotter_clear)
        b_bar.addWidget(self.lbl_blotter_detail, 1)
        bw_lay.addLayout(b_bar)

        self.blotter_tabs = QTabWidget()

        pos_tab = QWidget()
        pt_lay = QVBoxLayout(pos_tab)
        pt_lay.setContentsMargins(4, 4, 4, 4)
        self.pos_table = InstitutionalTable(("Symbol", "Side", "Qty", "Entry", "Mark", "uP&L", "Source"), sortable=True)
        self.pos_table.horizontalHeader().setMinimumSectionSize(42)
        self.pos_table.cellClicked.connect(self._on_pos_clicked)
        self.pos_table.itemSelectionChanged.connect(self._update_blotter_selection_preview)
        pt_lay.addWidget(self.pos_table)
        self.blotter_tabs.addTab(pos_tab, "OPEN POSITIONS && EXPOSURE")

        sig_tab = QWidget()
        st_lay = QVBoxLayout(sig_tab)
        st_lay.setContentsMargins(4, 4, 4, 4)
        self.sig_table = InstitutionalTable(("Trace ID", "Status", "Reason", "Contract", "Bias", "Sizing"), sortable=True)
        self.sig_table.cellClicked.connect(self._on_sig_clicked)
        self.sig_table.itemSelectionChanged.connect(self._update_blotter_selection_preview)
        st_lay.addWidget(self.sig_table)
        self.blotter_tabs.addTab(sig_tab, "CANDIDATE SIGNALS")

        hist_tab = QWidget()
        ht_lay = QVBoxLayout(hist_tab)
        ht_lay.setContentsMargins(4, 4, 4, 4)
        self.hist_table = InstitutionalTable(("Trade ID", "Instrument", "Dir", "Qty", "Entry", "Exit", "Net P&L", "Outcome"), sortable=True)
        self.hist_table.cellClicked.connect(self._on_hist_clicked)
        self.hist_table.itemSelectionChanged.connect(self._update_blotter_selection_preview)
        ht_lay.addWidget(self.hist_table)
        self.blotter_tabs.addTab(hist_tab, "TRADE HISTORY (PAPER)")

        evt_tab = QWidget()
        et_lay = QVBoxLayout(evt_tab)
        et_lay.setContentsMargins(4, 4, 4, 4)
        self.events_table = InstitutionalTable(("Time", "Sev", "Source", "Message"), sortable=True)
        self.events_table.horizontalHeader().setMinimumSectionSize(48)
        self.events_table.cellClicked.connect(self._on_evt_clicked)
        self.events_table.itemSelectionChanged.connect(self._update_blotter_selection_preview)
        et_lay.addWidget(self.events_table)
        self.blotter_tabs.addTab(evt_tab, "OPERATIONAL EVENTS")
        self.blotter_tabs.currentChanged.connect(lambda _i: self._apply_blotter_filter())

        bw_lay.addWidget(self.blotter_tabs, 1)
        v_master.addWidget(blotter_wrap)
        v_master.setSizes([255, 215, 200])
        lay.addWidget(v_master, 1)

    def _emit_drilldown(self, section: str, context: dict[str, str]) -> None:
        if callable(self._on_drilldown):
            self._on_drilldown(section, context)

    def _active_blotter_table(self) -> tuple[InstitutionalTable, str]:
        idx = self.blotter_tabs.currentIndex()
        mapping = (
            (self.pos_table, "open positions"),
            (self.sig_table, "candidate signals"),
            (self.hist_table, "closed PAPER trades"),
            (self.events_table, "operational events"),
        )
        return mapping[idx] if 0 <= idx < len(mapping) else (self.pos_table, "records")

    def _apply_blotter_filter(self) -> None:
        query = self.blotter_filter.text().strip().lower()
        table, empty_noun = self._active_blotter_table()
        visible = 0
        for r in range(table.rowCount()):
            if not query:
                match = True
            else:
                row_txt = " ".join(
                    (table.item(r, c).text() if table.item(r, c) is not None else "")
                    for c in range(table.columnCount())
                ).lower()
                match = query in row_txt
            table.setRowHidden(r, not match)
            if match:
                visible += 1
        if table.rowCount() == 0 and table is self.sig_table and not getattr(self, "_paper_session_active", False):
            self.lbl_blotter_detail.setText(NO_PAPER_SESSION_MESSAGE)
        elif table.rowCount() == 0:
            self.lbl_blotter_detail.setText(f"Empty: 0 {empty_noun}.")
        elif visible == 0:
            self.lbl_blotter_detail.setText(f"No matching {empty_noun} for '{query}' ({table.rowCount()} total).")
        else:
            self.lbl_blotter_detail.setText(f"Showing {visible}/{table.rowCount()} {empty_noun} • Click row to drill down.")

    def _update_blotter_selection_preview(self) -> None:
        table, _ = self._active_blotter_table()
        row = table.currentRow()
        if row < 0 or row >= table.rowCount():
            return
        parts = [
            table.item(row, c).text() if table.item(row, c) is not None else ""
            for c in range(table.columnCount())
        ]
        self.lbl_blotter_detail.setText("Selected: " + " | ".join(p for p in parts if p))

    def _on_pos_clicked(self, row: int, _col: int) -> None:
        self._update_blotter_selection_preview()
        item = self.pos_table.item(row, 0)
        if item is not None:
            self._emit_drilldown("Positions & Orders", {"symbol": item.text()})

    def _on_sig_clicked(self, row: int, _col: int) -> None:
        self._update_blotter_selection_preview()
        item = self.sig_table.item(row, 0)
        if item is not None:
            self._emit_drilldown("Trading Workspace", {"trace_id": item.text()})

    def _on_hist_clicked(self, row: int, _col: int) -> None:
        self._update_blotter_selection_preview()
        item = self.hist_table.item(row, 0)
        if item is not None:
            self._emit_drilldown("Trade Journal", {"trade_id": item.text()})

    def _on_evt_clicked(self, row: int, _col: int) -> None:
        self._update_blotter_selection_preview()
        ts = self.events_table.item(row, 0)
        src = self.events_table.item(row, 2)
        msg = self.events_table.item(row, 3)
        self._emit_drilldown(
            "System & Monitoring",
            {
                "timestamp": ts.text() if ts else "",
                "source": src.text() if src else "",
                "message": msg.text() if msg else "",
            },
        )

    def _load_older_bars(self, before_ts: str) -> CompletedBarsSnapshot:
        if self._read_bars_fn is None:
            return CompletedBarsSnapshot(
                symbol="NIFTY",
                timeframe=self._timeframe,
                bars=(),
                source=DATA_SOURCE_UNAVAILABLE,
                bar_source="UNAVAILABLE",
                last_bar_at="NOT AVAILABLE",
                age_seconds=None,
                freshness="UNAVAILABLE",
                error="No bars reader attached.",
            )
        try:
            return self._read_bars_fn(self._timeframe, before=before_ts)  # type: ignore[call-arg]
        except TypeError:
            return CompletedBarsSnapshot(
                symbol="NIFTY",
                timeframe=self._timeframe,
                bars=(),
                source=DATA_SOURCE_UNAVAILABLE,
                bar_source="UNAVAILABLE",
                last_bar_at="NOT AVAILABLE",
                age_seconds=None,
                freshness="UNAVAILABLE",
                error="Historical pagination unsupported by attached reader.",
            )

    def _set_timeframe(self, tf: str) -> None:
        self._timeframe = tf
        self.btn_1m.setObjectName("PrimaryGoldBtn" if tf == "1m" else "GhostBtn")
        self.btn_5m.setObjectName("PrimaryGoldBtn" if tf == "5m" else "GhostBtn")
        for b in (self.btn_1m, self.btn_5m):
            b.style().unpolish(b)
            b.style().polish(b)
        self._refresh_price_chart(force_fit=True)

    def _refresh_price_chart(self, *, force_fit: bool = False) -> None:
        if self._read_bars_fn is None:
            self.price_chart.set_bars([], label=f"NIFTY {self._timeframe}", force_fit=True)
            self.chart_panel.set_source(DATA_SOURCE_UNAVAILABLE)
            return
        bars_snap = self._read_bars_fn(self._timeframe)
        self.price_chart.set_bars(bars_snap.bars, label=f"NIFTY {bars_snap.timeframe}", force_fit=force_fit)
        age_txt = f"{bars_snap.age_seconds:.0f}s" if bars_snap.age_seconds is not None else "N/A"
        last_txt = bars_snap.last_bar_at if bars_snap.last_bar_at != "NOT AVAILABLE" else "NONE"
        if bars_snap.bars:
            short_last = last_txt[11:19] + " IST" if len(last_txt) >= 19 and "T" in last_txt else last_txt
            self.lbl_candle_meta.setText(
                f"TF: {bars_snap.timeframe} | {short_last} | {bars_snap.bar_source} | {bars_snap.freshness} ({age_txt})"
            )
            self.chart_panel.set_source("LIVE_ENGINE" if bars_snap.freshness == "FRESH" else "DEGRADED")
        else:
            err_txt = bars_snap.error or "No completed bars in PostgreSQL"
            self.lbl_candle_meta.setText(f"TF: {bars_snap.timeframe} | {bars_snap.freshness} | {err_txt}")
            self.chart_panel.set_source(DATA_SOURCE_UNAVAILABLE)

    def render(
        self,
        snap: DashboardSnapshot,
        paper: PaperWorkspaceSnapshot,
        perf: PerformanceSnapshot,
        journal_path: Path | None,
        *,
        risk: RiskConfigSnapshot | None = None,
        journal: TradeJournalSnapshot | None = None,
        intel: NiftyIntelligenceSnapshot | None = None,
        decision: TradeDecisionSnapshot | None = None,
        refresh_age_s: float = 0.0,
        live_intel: dict | None = None,
    ) -> None:
        self._last_snap = snap
        self.kpi_spot.val.setText(snap.nifty_spot)
        self.kpi_spot.sub.setText(f"{snap.market_session_status} • {snap.market_data_source}")
        ticks_txt = str(snap.accepted_ticks) if snap.accepted_ticks is not None else "N/A"
        last_tick_short = (
            snap.last_tick_at[11:19] + " IST"
            if "T" in snap.last_tick_at and len(snap.last_tick_at) >= 19
            else snap.last_tick_at
        )
        fresh_lbl, fresh_kind = _classify_data_freshness(snap)
        self.kpi_tick.val.setText(f"{last_tick_short} ({snap.tick_age_display})")
        self.kpi_tick.sub.setText(f"Conn: {snap.market_data_connection} • Fresh: {fresh_lbl} • Ticks: {ticks_txt}")
        if intel is not None and intel.available:
            self.kpi_candles.val.setText(f"{intel.bias} | {intel.trend}/{intel.momentum}")
            self.kpi_candles.sub.setText(f"1m:{intel.freshness_1m} • 5m:{intel.freshness_5m}")
        else:
            self.kpi_candles.val.setText(f"{paper.sentiment_bias} | 1m/5m")
            self.kpi_candles.sub.setText(snap.candle_freshness_status)

        pnl_val = paper.realised_pnl if paper.session_state != "UNAVAILABLE" else snap.todays_pnl
        self.kpi_pnl.val.setText(pnl_val)
        self.kpi_pnl.sub.setText(f"Source: {paper.data_source}")

        max_trades = risk.settings.get("max_trades_per_day", "3") if risk else "3"
        t_count = snap.todays_trade_count if snap.todays_trade_count is not None else 0
        self.kpi_trades.val.setText(f"{t_count} / {max_trades}")
        self.kpi_trades.sub.setText(f"WinRate: {perf.win_rate}")
        self.kpi_sup.val.setText(f"{snap.supervisor_state} / {snap.persistence_health_state}")
        self.kpi_sup.sub.setText(f"Refresh: {refresh_age_s:.1f}s")

        self._refresh_price_chart()

        # Band 2 Right: Market Intelligence & Depth
        if intel is not None and intel.available:
            bias_kind = "OK" if intel.bias == "BULLISH" else ("ERROR" if intel.bias == "BEARISH" else None)
            self.mi_panel.set_source("LIVE_ENGINE" if intel.freshness_5m == "FRESH" else "DEGRADED")
            if decision is not None:
                cur = decision.current
                dec_kind = (
                    "OK"
                    if cur.final_decision == "QUALIFIED"
                    else ("WARN" if cur.final_decision == "WAIT" else "ERROR")
                )
                risk_kind = "OK" if cur.risk_status == "APPROVED" else "ERROR"
                self.mi_matrix.set_entries(
                    [
                        ("Bias / Str", f"{intel.bias} ({intel.strength})", bias_kind),
                        ("Trend / Mom", f"{intel.trend} / {intel.momentum} ({intel.momentum_pct}%)", None),
                        ("Supp / Res", f"{intel.support} / {intel.resistance}", None),
                        ("Current Setup", cur.setup_classification, None),
                        ("Current Decision", f"{cur.final_decision} ({cur.confirmation_status})", dec_kind),
                        ("Risk Budget / Last 5m", f"{_risk_budget_label(cur.risk_status)} | {intel.last_5m_at}", risk_kind),
                    ]
                )
                self.lbl_mi_rationale.setText(f"Reason: {cur.explanation}")
            else:
                self.mi_matrix.set_entries(
                    [
                        ("Bias / Str", f"{intel.bias} ({intel.strength})", bias_kind),
                        ("Trend / Mom", f"{intel.trend} / {intel.momentum} ({intel.momentum_pct}%)", None),
                        ("Supp / Res", f"{intel.support} / {intel.resistance}", None),
                        ("Strategy", intel.strategy_assessment, None),
                        ("Candidate", intel.candidate_status, "WARN" if intel.candidate_status == "NO_SUITABLE_CANDIDATE" else "ERROR"),
                        ("Last 5m", intel.last_5m_at, None),
                    ]
                )
                self.lbl_mi_rationale.setText(f"Reason: {intel.rejection_reason}")
            self.depth_matrix.set_entries(
                [
                    ("Underlying", f"NIFTY 50 ({intel.last_close})", None),
                    ("Volatility%", f"{intel.volatility_pct}%", None),
                    ("VWAP", intel.vwap, "UNAVAILABLE" if intel.vwap == "UNAVAILABLE" else None),
                    ("Sentiment", intel.sentiment, "UNAVAILABLE" if intel.sentiment == "UNAVAILABLE" else None),
                    ("IV / PCR", "UNAVAILABLE (NFO deferred)", "UNAVAILABLE"),
                    ("Warnings", ", ".join(intel.warnings[:3]) if intel.warnings else "NONE", None),
                ]
            )
        else:
            self.mi_panel.set_source(paper.data_source)
            self.mi_matrix.set_entries(
                [
                    ("Phase", paper.lifecycle_phase, None),
                    ("Evaluation", paper.evaluation_status, None),
                    ("Sentiment", paper.sentiment_bias, None),
                    ("Contract", paper.candidate_symbol, None),
                    ("Options Gate", f"{paper.options_market_allowed} ({paper.options_market_reason})", "OK" if paper.options_market_allowed else "ERROR"),
                    ("Signal Time", paper.signal_timestamp, None),
                ]
            )
            self.lbl_mi_rationale.setText(f"Rationale: {paper.entry_rationale}")

            self.depth_matrix.set_entries(
                [
                    ("Underlying", paper.underlying_state, None),
                    ("Candle Fresh", snap.candle_freshness_status, None),
                    ("Bid/Ask Depth", "UNAVAILABLE", "UNAVAILABLE"),
                    ("Order Book", "UNAVAILABLE", "UNAVAILABLE"),
                    ("IV / PCR", "UNAVAILABLE", "UNAVAILABLE"),
                    ("Vol Regime", *live_regime_entry(live_intel)),
                ]
            )
        self.live_intel_panel.render(live_intel)

        # Band 3: Equity, Risk & Drawdown, Analytics & System Health
        eq_points, eq_dates, _ = load_analytics_series(journal_path)
        eq_color = QORVEX_COLORS["emerald"] if (eq_points and eq_points[-1] >= 0) else QORVEX_COLORS["crimson"]
        self.equity_chart.set_series(eq_points, label="PAPER Equity", color=eq_color, timestamps=eq_dates)

        max_exp = _safe_float(paper.max_exposure) or 10000.0
        used_exp = 0.0
        if paper.open_position is not None:
            mk = _safe_float(paper.open_position.mark_price) or _safe_float(paper.open_position.entry_price) or 0.0
            used_exp = mk * float(paper.open_position.quantity)
        self.meter_exposure.set_utilization(f"₹{used_exp:,.0f} / ₹{max_exp:,.0f}", used_exp / max(1.0, max_exp))

        daily_ceil = _safe_float(paper.daily_loss_ceiling) or 400.0
        realised_num = _safe_float(pnl_val) or 0.0
        loss_used = max(0.0, -realised_num)
        self.meter_loss.set_utilization(f"₹{loss_used:,.0f} / ₹{daily_ceil:,.0f}", loss_used / max(1.0, daily_ceil))

        trades_num = float(t_count)
        max_t_num = _safe_float(str(max_trades)) or 3.0
        self.meter_trades.set_utilization(f"{int(trades_num)} / {int(max_t_num)}", trades_num / max(1.0, max_t_num))
        risk_dd_txt = (
            _risk_budget_label(decision.current.risk_status)
            if (decision is not None and paper.risk_decision in ("NONE", "NOT AVAILABLE", ""))
            else f"Risk: {paper.risk_decision}"
        )
        self.lbl_dd_meta.setText(f"MaxDD: {perf.max_drawdown}  |  {risk_dd_txt} ({paper.risk_profile_id})")

        self.analytics_panel.set_source(snap.feed_overall_state)
        self.analytics_matrix.set_entries(
            [
                ("Closed / Win%", f"{perf.closed_trades} / {perf.win_rate}", None),
                ("Net P&L / PF", f"{perf.total_net_pnl} / {perf.profit_factor}", None),
                ("Avg Win/Loss", f"{perf.average_win} / {perf.average_loss}", None),
                ("Feed Conn", snap.market_data_connection, "OK" if snap.market_data_connection == "CONNECTED" else ("ERROR" if snap.market_data_connection == "ERROR" else "WARN")),
                ("Mkt Session", "OPEN" if "OPEN" in snap.market_session_status else ("CLOSED" if "CLOSED" in snap.market_session_status else "UNKNOWN"), None),
                ("Freshness", fresh_lbl, fresh_kind),
                ("Collector", snap.collector_process_state, snap.collector_process_state),
                ("Database", snap.persistence_health_state, snap.persistence_health_state),
                ("Data Quality", snap.data_quality_detail, _quality_kind(snap)),
                ("Reconcile", snap.reconciliation_health_state, snap.reconciliation_health_state),
                ("Recovery", snap.supervisor_state, snap.supervisor_state),
                ("REAL Exec", "DISABLED" if not snap.real_execution_available else "ENABLED", "DISABLED" if not snap.real_execution_available else "OK"),
                *_execution_readiness_summary_rows(snap),
                *_m11_dashboard_rows(snap),
            ]
        )

        # Band 4: Full-Width Blotters
        self.pos_table.set_rows(
            [
                (p.symbol, p.side, str(p.quantity), p.entry_price, p.mark_price, p.unrealized_pnl, p.data_source)
                for p in snap.open_positions
            ],
            numeric_cols={2, 3, 4, 5},
        )
        self._paper_session_active = _paper_session_active(paper)
        self.sig_table.set_rows(
            [(c.trace_id, c.status, c.reason_display, c.selected_symbol, c.bias, c.sizing_reason) for c in paper.candidates]
        )
        if journal is not None:
            self.hist_table.set_rows(
                [
                    (t.trade_id, t.instrument, t.direction, str(t.quantity), t.entry_price, t.exit_price, t.net_pnl, t.outcome)
                    for t in journal.trades[:20]
                ],
                numeric_cols={3, 4, 5, 6},
            )
        self.events_table.set_rows([(e.timestamp, e.severity, e.source, e.message) for e in snap.recent_events[:15]])
        self._apply_blotter_filter()


class TradingWorkspaceScreen(QWidget):
    """Screen 2: Multi-Pane PAPER Trading Workstation."""

    def __init__(
        self,
        project_root: Path,
        send_command: Callable[[DeskCommand], DeskCommandResult],
        on_refresh: Callable[[], None],
        read_bars_fn: Callable[[str], CompletedBarsSnapshot] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._project_root = project_root
        self._send_command = send_command
        self._on_refresh = on_refresh
        self._read_bars_fn = read_bars_fn
        self._timeframe = "1m"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)

        # Zone A: Compact Market Header Strip
        mkt_strip = QFrame()
        mkt_strip.setObjectName("KpiStrip")
        mkt_strip.setMaximumHeight(50)
        m_lay = QHBoxLayout(mkt_strip)
        m_lay.setContentsMargins(4, 2, 4, 2)
        m_lay.setSpacing(2)
        self.tw_kpi_spot = KpiCell("NIFTY 50 SPOT")
        self.tw_kpi_chg = KpiCell("SESSION CHANGE")
        self.tw_kpi_feed = KpiCell("FEED / FRESHNESS")
        self.tw_kpi_regime = KpiCell("REGIME / BIAS")
        self.tw_kpi_dec = KpiCell("CURRENT DECISION")
        self.tw_kpi_risk = KpiCell("RISK AUTHORITY")
        for idx, cell in enumerate(
            (self.tw_kpi_spot, self.tw_kpi_chg, self.tw_kpi_feed, self.tw_kpi_regime, self.tw_kpi_dec, self.tw_kpi_risk)
        ):
            if idx > 0:
                m_lay.addWidget(_v_divider())
            m_lay.addWidget(cell, 1)
        lay.addWidget(mkt_strip)

        outer_split = QSplitter(Qt.Orientation.Vertical)
        outer_split.setHandleWidth(3)

        # Top Split: Zone B Chart (Left) | Zones C, D, E Context & Decision (Right)
        top_split = QSplitter(Qt.Orientation.Horizontal)
        top_split.setHandleWidth(3)

        self.chart_panel = QorvexPanel("NIFTY CANDLESTICK WORKSPACE", DATA_SOURCE_UNAVAILABLE)
        self.btn_1m = QPushButton("1m")
        self.btn_5m = QPushButton("5m")
        for btn, tf in ((self.btn_1m, "1m"), (self.btn_5m, "5m")):
            btn.setObjectName("PrimaryGoldBtn" if tf == "1m" else "GhostBtn")
            btn.setFixedHeight(20)
            btn.clicked.connect(lambda _c=False, t=tf: self._set_tf(t))
        self.btn_fit_chart = QPushButton("Fit")
        self.btn_fit_chart.setObjectName("GhostBtn")
        self.btn_fit_chart.setFixedHeight(20)
        self.lbl_spot_hdr = QLabel("TF: 1m | Bars: --")
        self.lbl_spot_hdr.setObjectName("MonoValue")
        self.chart_panel.header_layout.insertWidget(1, self.btn_1m)
        self.chart_panel.header_layout.insertWidget(2, self.btn_5m)
        self.chart_panel.header_layout.insertWidget(3, self.btn_fit_chart)
        self.chart_panel.header_layout.insertWidget(4, self.lbl_spot_hdr)
        self.chart = FinancialCandlestickChart(
            "NO COMPLETED NIFTY BARS LOADED  •  Awaiting completed_bars / collector feed",
            load_older_fn=self._load_older_bars,
        )
        self.btn_fit_chart.clicked.connect(self.chart.fit_view)
        self.chart_panel.body_layout.addWidget(self.chart, 1)
        top_split.addWidget(self.chart_panel)

        ctx_split = QSplitter(Qt.Orientation.Vertical)
        ctx_split.setHandleWidth(3)

        # Zone C: Market Context Panel
        self.mkt_ctx_panel = QorvexPanel("MARKET CONTEXT & LEVELS", DATA_SOURCE_UNAVAILABLE)
        self.mkt_ctx_matrix = KeyValueMatrix(columns=2)
        self.mkt_ctx_panel.body_layout.addWidget(self.mkt_ctx_matrix)
        ctx_split.addWidget(self.mkt_ctx_panel)

        # Zone D: Trade Analysis & Decision Panel
        self.ctx_panel = QorvexPanel("TRADE ANALYSIS & DECISION", DATA_SOURCE_UNAVAILABLE)
        self.ctx_matrix = KeyValueMatrix(columns=2)
        self.ctx_panel.body_layout.addWidget(self.ctx_matrix)
        self.lbl_rationale = QLabel("Rationale: --")
        self.lbl_rationale.setObjectName("MonoValue")
        self.lbl_rationale.setWordWrap(True)
        self.lbl_rationale.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.ctx_panel.body_layout.addWidget(self.lbl_rationale)
        ctx_split.addWidget(self.ctx_panel)

        # Zone E: Deterministic Risk Authority & Options Context
        self.rsk_panel = QorvexPanel("DETERMINISTIC RISK & OPTIONS CONTEXT", "READ_ONLY_LOCAL")
        rsk_body = QWidget()
        rsk_body.setStyleSheet(f"background: {QORVEX_COLORS['bg_surface']};")
        rsk_lay = QVBoxLayout(rsk_body)
        rsk_lay.setContentsMargins(0, 0, 0, 0)
        rsk_lay.setSpacing(4)
        self.rsk_matrix = KeyValueMatrix(columns=2)
        self.rsk_matrix.setStyleSheet(f"background: {QORVEX_COLORS['bg_surface']};")
        rsk_lay.addWidget(self.rsk_matrix)
        self.lbl_rsk_summary = QLabel("Risk Summary: --")
        self.lbl_rsk_summary.setObjectName("MonoValue")
        self.lbl_rsk_summary.setWordWrap(True)
        self.lbl_rsk_summary.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        rsk_lay.addWidget(self.lbl_rsk_summary)
        rsk_lay.addStretch(1)
        self.rsk_scroll = QScrollArea()
        self.rsk_scroll.setWidgetResizable(True)
        self.rsk_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.rsk_scroll.setStyleSheet(
            f"QScrollArea {{ background: {QORVEX_COLORS['bg_surface']}; border: none; }}"
        )
        self.rsk_scroll.setWidget(rsk_body)
        self.rsk_panel.body_layout.addWidget(self.rsk_scroll, 1)
        ctx_split.addWidget(self.rsk_panel)

        ctx_split.setSizes([110, 150, 200])
        top_split.addWidget(ctx_split)
        top_split.setSizes([760, 610])
        outer_split.addWidget(top_split)

        # Zone F: Bottom Split: PAPER Controls & Position State (Left) | Candidate Evaluation Blotter (Right)
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.ctrl_panel = QorvexPanel("PAPER EXECUTION & POSITION STATE", DATA_SOURCE_UNAVAILABLE)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        self._action_buttons: dict[str, QPushButton] = {}
        for label, action, obj_name in (
            ("Confirm Risk", "paper_confirm_risk", "SecondaryBtn"),
            ("Start PAPER", "paper_start", "PrimaryGoldBtn"),
            ("Pause", "paper_pause", "SecondaryBtn"),
            ("Resume", "paper_resume", "SecondaryBtn"),
            ("Stop PAPER", "paper_stop", "DestructiveBtn"),
        ):
            btn = QPushButton(label)
            btn.setObjectName(obj_name)
            btn.clicked.connect(lambda _c=False, a=action: self._run_action(a))
            btn_row.addWidget(btn)
            self._action_buttons[action] = btn
        self._refresh_button = QPushButton("Refresh")
        self._refresh_button.setObjectName("GhostBtn")
        self._refresh_button.setToolTip("Refresh workspace telemetry and engine state.")
        self._refresh_button.clicked.connect(self._handle_refresh_clicked)
        btn_row.addWidget(self._refresh_button)
        self.ctrl_panel.body_layout.addLayout(btn_row)

        self.exec_matrix = KeyValueMatrix(columns=2)
        self.ctrl_panel.body_layout.addWidget(self.exec_matrix)
        self.lbl_feedback = QLabel("PAPER session controls ready (real execution disabled).")
        self.lbl_feedback.setObjectName("MutedText")
        self.lbl_feedback.setWordWrap(True)
        self.ctrl_panel.body_layout.addWidget(self.lbl_feedback)
        bot_split.addWidget(self.ctrl_panel)

        self.cand_panel = QorvexPanel("CANDIDATE EVALUATION BLOTTER", DATA_SOURCE_UNAVAILABLE)
        self.lbl_cand_empty = QLabel(NO_PAPER_SESSION_MESSAGE)
        self.lbl_cand_empty.setObjectName("MonoValue")
        self.cand_panel.body_layout.addWidget(self.lbl_cand_empty)
        self.cand_table = InstitutionalTable(("Trace ID", "Status", "Reason", "Contract", "Bias", "Sizing"), sortable=True)
        self.cand_panel.body_layout.addWidget(self.cand_table)
        bot_split.addWidget(self.cand_panel)
        bot_split.setSizes([520, 850])
        outer_split.addWidget(bot_split)

        self.breakout_intel_panel = BreakoutIntelPanel()
        outer_split.addWidget(self.breakout_intel_panel)

        outer_split.setSizes([435, 225, 200])
        lay.addWidget(outer_split, 1)

    def _load_older_bars(self, before_ts: str) -> CompletedBarsSnapshot:
        if self._read_bars_fn is None:
            return CompletedBarsSnapshot(
                symbol="NIFTY",
                timeframe=self._timeframe,
                bars=(),
                source=DATA_SOURCE_UNAVAILABLE,
                bar_source="UNAVAILABLE",
                last_bar_at="NOT AVAILABLE",
                age_seconds=None,
                freshness="UNAVAILABLE",
                error="No bars reader attached.",
            )
        try:
            return self._read_bars_fn(self._timeframe, before=before_ts)  # type: ignore[call-arg]
        except TypeError:
            return CompletedBarsSnapshot(
                symbol="NIFTY",
                timeframe=self._timeframe,
                bars=(),
                source=DATA_SOURCE_UNAVAILABLE,
                bar_source="UNAVAILABLE",
                last_bar_at="NOT AVAILABLE",
                age_seconds=None,
                freshness="UNAVAILABLE",
                error="Historical pagination unsupported by attached reader.",
            )

    def _refresh_chart(self, spot_txt: str = "--", mkt_ts: str = "--", *, force_fit: bool = False) -> CompletedBarsSnapshot | None:
        if self._read_bars_fn is None:
            self.chart.set_bars([], label=f"NIFTY {self._timeframe}", force_fit=True)
            self.chart_panel.set_source(DATA_SOURCE_UNAVAILABLE)
            self.lbl_spot_hdr.setText(f"TF: {self._timeframe} | Bars: UNAVAILABLE")
            return None
        bars_snap = self._read_bars_fn(self._timeframe)
        self.chart.set_bars(bars_snap.bars, label=f"NIFTY {bars_snap.timeframe}", force_fit=force_fit)
        age_txt = f"{bars_snap.age_seconds:.0f}s" if bars_snap.age_seconds is not None else "N/A"
        last_txt = bars_snap.last_bar_at if bars_snap.last_bar_at != "NOT AVAILABLE" else "NONE"
        short_last = last_txt[11:19] + " IST" if len(last_txt) >= 19 and "T" in last_txt else last_txt
        hist_tag = "LIVE/FRESH" if bars_snap.freshness == "FRESH" else "HIST/STALE"
        self.lbl_spot_hdr.setText(
            f"TF: {bars_snap.timeframe} | {short_last} | {bars_snap.bar_source} | {hist_tag} ({age_txt})"
        )
        if bars_snap.bars:
            self.chart_panel.set_source("LIVE_ENGINE" if bars_snap.freshness == "FRESH" else "DEGRADED")
        else:
            self.chart_panel.set_source(DATA_SOURCE_UNAVAILABLE)
        return bars_snap

    def _set_tf(self, tf: str) -> None:
        self._timeframe = tf
        self.btn_1m.setObjectName("PrimaryGoldBtn" if tf == "1m" else "GhostBtn")
        self.btn_5m.setObjectName("PrimaryGoldBtn" if tf == "5m" else "GhostBtn")
        for b in (self.btn_1m, self.btn_5m):
            b.style().unpolish(b)
            b.style().polish(b)
        self._refresh_chart(force_fit=True)

    def _set_feedback(self, text: str, *, tone: str = "muted") -> None:
        color_map = {
            "positive": QORVEX_COLORS["emerald"],
            "negative": QORVEX_COLORS["crimson"],
            "gold": QORVEX_COLORS["gold"],
            "muted": QORVEX_COLORS["muted"],
        }
        color = color_map.get(tone, QORVEX_COLORS["muted"])
        self.lbl_feedback.setStyleSheet(f"color: {color};")
        self.lbl_feedback.setText(text)

    def _handle_refresh_clicked(self) -> None:
        self._refresh_button.setEnabled(False)
        self._set_feedback("Refreshing PAPER workspace telemetry...", tone="gold")
        try:
            self._on_refresh()
        finally:
            self._refresh_button.setEnabled(True)
        self._set_feedback("Workspace telemetry refreshed.", tone="muted")

    def _run_action(self, action: str) -> None:
        for btn in self._action_buttons.values():
            btn.setEnabled(False)
        self._set_feedback(f"Executing {action}...", tone="gold")
        try:
            res = self._send_command(DeskCommand(action=action))
        except Exception as exc:  # noqa: BLE001
            self._set_feedback(f"[ERROR] {action} failed: {exc}", tone="negative")
            self._on_refresh()
            return
        if res.accepted:
            suffix = (
                " Click 'Start PAPER' to begin session."
                if action == "paper_confirm_risk"
                else ""
            )
            self._set_feedback(f"[{res.status}] {res.message}{suffix}", tone="positive")
        else:
            self._set_feedback(f"[{res.status}] {res.message}", tone="negative")
        self._on_refresh()

    def render(
        self,
        snap: PaperWorkspaceSnapshot,
        decision: TradeDecisionSnapshot | None = None,
        *,
        dash: DashboardSnapshot | None = None,
        intel: NiftyIntelligenceSnapshot | None = None,
        live_intel: dict | None = None,
    ) -> None:
        self.breakout_intel_panel.render(live_intel)
        bars_snap = self._refresh_chart(snap.nifty_spot, snap.market_timestamp)
        cur_dec = decision.current if decision is not None else None

        # Zone A: Market Header Strip
        spot_val = dash.nifty_spot if (dash is not None and dash.nifty_spot != "NOT AVAILABLE") else snap.nifty_spot
        sess_txt = dash.market_session_status if dash is not None else "UNKNOWN"
        mkt_src = dash.market_data_source if dash is not None else snap.data_source
        self.tw_kpi_spot.val.setText(spot_val)
        self.tw_kpi_spot.sub.setText(f"{sess_txt} • {mkt_src}")

        if bars_snap is not None and bars_snap.bars:
            b0, b1 = bars_snap.bars[0], bars_snap.bars[-1]
            chg = b1.close - b0.open
            chg_pct = (chg / b0.open * 100.0) if b0.open else 0.0
            sign = "+" if chg >= 0 else ""
            self.tw_kpi_chg.val.setText(f"{sign}{chg:,.2f} ({sign}{chg_pct:.2f}%)")
            self.tw_kpi_chg.sub.setText(f"TF: {bars_snap.timeframe} • n={len(bars_snap.bars)} loaded")
        else:
            self.tw_kpi_chg.val.setText("UNAVAILABLE")
            self.tw_kpi_chg.sub.setText(f"TF: {self._timeframe} • No completed bars")

        if dash is not None:
            fresh_lbl, _ = _classify_data_freshness(dash)
            lt = dash.last_tick_at[11:19] + " IST" if "T" in dash.last_tick_at and len(dash.last_tick_at) >= 19 else dash.last_tick_at
            self.tw_kpi_feed.val.setText(f"{lt} ({dash.tick_age_display})")
            self.tw_kpi_feed.sub.setText(
                f"Conn: {dash.market_data_connection} • Fresh: {fresh_lbl} • Quality: {dash.data_quality_detail}"
            )
        else:
            self.tw_kpi_feed.val.setText(snap.market_timestamp)
            self.tw_kpi_feed.sub.setText(f"Feed: {snap.feed_overall_state}")

        if intel is not None and intel.available:
            self.tw_kpi_regime.val.setText(f"{intel.bias} | {intel.trend}/{intel.momentum}")
            self.tw_kpi_regime.sub.setText(f"Vol: {intel.volatility_pct}% • Mom: {intel.momentum_pct}%")
        else:
            self.tw_kpi_regime.val.setText(cur_dec.market_bias if cur_dec else snap.sentiment_bias)
            self.tw_kpi_regime.sub.setText(cur_dec.regime if cur_dec else "Intelligence unavailable")

        if cur_dec is not None:
            self.tw_kpi_dec.val.setText(f"{cur_dec.final_decision} ({cur_dec.confirmation_status})")
            self.tw_kpi_dec.sub.setText(f"Setup: {cur_dec.setup_classification}")
        else:
            self.tw_kpi_dec.val.setText(snap.evaluation_status)
            self.tw_kpi_dec.sub.setText("Index decision unavailable")

        budget_from_decision = cur_dec is not None and snap.risk_decision in ("NONE", "NOT AVAILABLE", "")
        eff_risk_dec = _risk_budget_label(cur_dec.risk_status) if budget_from_decision else snap.risk_decision
        eff_risk_reason = (
            cur_dec.risk_summary
            if (cur_dec is not None and snap.risk_reason in ("NONE", "NOT AVAILABLE", ""))
            else snap.risk_reason
        )
        self.tw_kpi_risk.val.setText(eff_risk_dec if budget_from_decision else f"Policy: {eff_risk_dec}")
        self.tw_kpi_risk.sub.setText(_runtime_risk_label(snap.risk_confirmed))

        # Zone C: Market Context & Levels
        if intel is not None and intel.available:
            self.mkt_ctx_panel.set_source("LIVE_ENGINE" if intel.freshness_5m == "FRESH" else "DEGRADED")
            self.mkt_ctx_matrix.set_entries(
                [
                    ("Regime", f"{intel.trend} / {intel.momentum}", None),
                    ("Bias / Str", f"{intel.bias} ({intel.strength})", "OK" if intel.bias == "BULLISH" else ("ERROR" if intel.bias == "BEARISH" else None)),
                    ("Momentum %", f"{intel.momentum_pct}%", None),
                    ("Volatility %", f"{intel.volatility_pct}%", None),
                    ("Support", intel.support, None),
                    ("Resistance", intel.resistance, None),
                    ("VWAP", intel.vwap, "UNAVAILABLE" if intel.vwap == "UNAVAILABLE" else None),
                    ("Sentiment", intel.sentiment, "UNAVAILABLE" if intel.sentiment == "UNAVAILABLE" else None),
                ]
            )
        else:
            self.mkt_ctx_panel.set_source(DATA_SOURCE_UNAVAILABLE)
            self.mkt_ctx_matrix.set_entries(
                [
                    ("Regime", cur_dec.regime if cur_dec else "UNAVAILABLE", "UNAVAILABLE"),
                    ("Bias", cur_dec.market_bias if cur_dec else snap.sentiment_bias, None),
                    ("Support", "UNAVAILABLE", "UNAVAILABLE"),
                    ("Resistance", "UNAVAILABLE", "UNAVAILABLE"),
                    ("VWAP", "UNAVAILABLE", "UNAVAILABLE"),
                    ("Sentiment", "UNAVAILABLE", "UNAVAILABLE"),
                ]
            )

        # Zone D: Trade Analysis & Decision
        self.ctx_panel.set_source(snap.data_source)
        dec_kind = (
            "OK"
            if (cur_dec and cur_dec.final_decision == "QUALIFIED")
            else ("WARN" if (cur_dec and cur_dec.final_decision == "WAIT") else "ERROR")
        )
        hist_q_full = _latest_historical_qualified(decision)
        if "T" in hist_q_full and "@" in hist_q_full:
            prefix, ts_part = hist_q_full.split("@", 1)
            t_idx = ts_part.find("T")
            hhmm = ts_part[t_idx + 1 : t_idx + 6] if t_idx >= 0 else ts_part.strip()[:10]
            hist_q_short = f"{prefix.strip()} @ {hhmm}"
        else:
            hist_q_short = hist_q_full
        if snap.open_position is not None:
            levels_txt = f"E:{snap.open_position.entry_price} M:{snap.open_position.mark_price}"
        else:
            levels_txt = "N/A (No active trade)"
        self.ctx_matrix.set_entries(
            [
                ("Underlying", snap.underlying_state, None),
                ("Current Setup", cur_dec.setup_classification if cur_dec else snap.evaluation_status, None),
                ("Current Decision", f"{cur_dec.final_decision} ({cur_dec.confirmation_status})" if cur_dec else snap.evaluation_status, dec_kind if cur_dec else None),
                ("Signal Dir", cur_dec.market_bias if cur_dec else snap.sentiment_bias, None),
                ("Entry / Levels", levels_txt, None),
                ("Execution Scope", "INDEX ONLY (NFO deferred)", "WARN" if not snap.options_market_allowed else "OK"),
                ("Hist. Qualified", hist_q_short, None),
                ("Options Gate", f"{snap.options_market_allowed} ({snap.options_market_reason})", "OK" if snap.options_market_allowed else "ERROR"),
                _qualification_entry(decision),
                _provisional_plan_entry(decision),
            ]
        )
        rationale_txt = (
            cur_dec.explanation
            if (
                cur_dec
                and snap.entry_rationale
                in (
                    "NONE",
                    "NOT AVAILABLE",
                    "",
                    "Attach a LivePaperApplication service to observe evaluations.",
                )
            )
            else snap.entry_rationale
        )
        self.lbl_rationale.setText(f"Decision / Rationale: {rationale_txt}")

        # Zone E: Deterministic Risk & Options Context
        session_confirm_txt = "CONFIRMED" if snap.risk_confirmed else "PENDING (Confirm Risk)"
        self.rsk_matrix.set_entries(
            [
                ("Policy Risk Eval", eff_risk_dec, "OK" if eff_risk_dec == "APPROVED" else ("ERROR" if eff_risk_dec == "REJECTED" else None)),
                ("Session Confirm", session_confirm_txt, "OK" if snap.risk_confirmed else "AMBER"),
                ("Per-Trade Risk", f"₹{snap.per_trade_risk}", None),
                ("Daily Loss Cap", f"₹{snap.daily_loss_ceiling}", None),
                ("Max Exposure", f"₹{snap.max_exposure}", None),
                ("Runtime Profile", snap.risk_profile_id, "OK" if snap.risk_confirmed else "AMBER"),
                ("Options Chain", "UNAVAILABLE (NFO deferred)", "UNAVAILABLE"),
                ("IV / PCR", "UNAVAILABLE (NFO deferred)", "UNAVAILABLE"),
            ]
        )
        confirm_note = (
            ""
            if snap.risk_confirmed
            else " • Runtime PAPER confirmation pending (Confirm Risk required before Start PAPER)."
        )
        if dash is None:
            ready_note = "Exec Ready UNAVAILABLE — dashboard snapshot missing"
        else:
            compact = dict((label, text) for label, text, _kind in _execution_readiness_compact_rows(dash))
            m9 = getattr(dash, "m9_execution", None)
            m9_txt = "DISABLED" if isinstance(m9, dict) and m9.get("execution_disabled") is True else "UNAVAILABLE"
            m10 = getattr(dash, "m10_readiness", None)
            m10_txt = "DISABLED" if isinstance(m10, dict) and m10.get("execution_disabled") is True else "UNAVAILABLE"
            m11 = getattr(dash, "m11_execution", None)
            m11_txt = "DISABLED" if isinstance(m11, dict) and m11.get("execution_disabled") is True else "UNAVAILABLE"
            ready_note = (
                f"Exec Ready {compact.get('Exec Ready', 'NOT_READY')} • "
                f"Observe {compact.get('Observe', 'UNAVAILABLE')} • "
                f"M9 {m9_txt} • M10 {m10_txt} • M11 {m11_txt}"
            )
        self.lbl_rsk_summary.setText(f"{ready_note}\nRisk Summary: {eff_risk_reason}{confirm_note}")
        exec_txt = "UNAVAILABLE"
        obs_txt = "UNAVAILABLE"
        if dash is not None:
            compact = dict((label, text) for label, text, _kind in _execution_readiness_compact_rows(dash))
            exec_txt = compact.get("Exec Ready", "NOT_READY")
            obs_txt = compact.get("Observe", "UNAVAILABLE")
        confirm_short = "CONFIRMED" if snap.risk_confirmed else "NOT CONFIRMED"
        self.tw_kpi_risk.sub.setText(f"{confirm_short} • Exec {exec_txt} • Obs {obs_txt}")

        # Zone F: PAPER Controls & Position State + Blotter
        is_disconnected = snap.session_state == "DISCONNECTED"
        is_running = snap.session_state in ("RUNNING", "APP_RUNNING")
        is_paused = snap.session_state in ("PAUSED", "APP_PAUSED")
        is_active = is_running or is_paused
        self._action_buttons["paper_confirm_risk"].setEnabled((not is_disconnected) and (not is_active))
        self._action_buttons["paper_confirm_risk"].setToolTip(
            "Stop active PAPER session before re-confirming risk."
            if is_active
            else "Confirm active owner-approved risk profile for this PAPER session."
        )
        self._action_buttons["paper_start"].setEnabled((not is_disconnected) and (not is_active) and snap.risk_confirmed)
        self._action_buttons["paper_pause"].setEnabled((not is_disconnected) and is_running)
        self._action_buttons["paper_resume"].setEnabled((not is_disconnected) and is_paused)
        self._action_buttons["paper_stop"].setEnabled((not is_disconnected) and is_active)
        if is_disconnected:
            self._action_buttons["paper_start"].setToolTip("Engine service disconnected.")
        elif is_active:
            self._action_buttons["paper_start"].setToolTip("PAPER session already active.")
        elif not snap.risk_confirmed:
            self._action_buttons["paper_start"].setToolTip("Confirm Risk required before Start PAPER.")
        elif not snap.options_market_allowed:
            self._action_buttons["paper_start"].setToolTip("Start PAPER session (requires live NFO options availability).")
        else:
            self._action_buttons["paper_start"].setToolTip("Start continuous PAPER trading session.")

        self.ctrl_panel.set_source(snap.session_state)
        pos_txt = (
            f"{snap.open_position.symbol} x{snap.open_position.quantity} (uPnL {snap.open_position.unrealized_pnl})"
            if snap.open_position
            else "FLAT / NONE"
        )
        self.exec_matrix.set_entries(
            [
                ("Session", snap.session_state, snap.session_state),
                ("Controller", snap.controller_state, None),
                ("Runtime", snap.runtime_state, None),
                ("Admits", str(snap.admits_allowed), "OK" if snap.admits_allowed else "AMBER"),
                ("Position", pos_txt, None),
                ("Realised P&L", snap.realised_pnl, None),
            ]
        )
        self.cand_panel.set_source(snap.data_source)
        self.cand_table.set_rows(
            [(c.trace_id, c.status, c.reason_display, c.selected_symbol, c.bias, c.sizing_reason) for c in snap.candidates]
        )
        if snap.candidates:
            self.lbl_cand_empty.setText(f"{len(snap.candidates)} candidate(s) evaluated.")
        elif not _paper_session_active(snap):
            self.lbl_cand_empty.setText(NO_PAPER_SESSION_MESSAGE)
        else:
            self.lbl_cand_empty.setText(
                "0 candidate signals evaluated in this PAPER session (NFO options access deferred)."
            )

    def focus_candidate(self, trace_id: str) -> None:
        if not trace_id:
            return
        for row in range(self.cand_table.rowCount()):
            item = self.cand_table.item(row, 0)
            if item is not None and item.text() == trace_id:
                self.cand_table.selectRow(row)
                break


class StrategiesScreen(QWidget):
    """Screen 3: Strategy Intelligence & Configuration Centre (INDEX-ONLY DATA MODE)."""

    _PIPELINES: tuple[dict[str, str], ...] = (
        {
            "id": "trade_decision_v1",
            "label": "NIFTY Trade Decision Engine v1 (Index Analysis)",
            "identity": "NIFTY Trade Decision Engine v1 (trade_decision_engine.py)",
            "purpose": "Index regime, sentiment, momentum, volatility & risk gate.",
            "underlying": "NIFTY 50 Index (NIFTY -> NIFTY 50)",
            "timeframes": "1m, 5m",
            "scope": "NIFTY INDEX DATA ONLY (NFO deferred)",
            "limitations": "Index analysis only; options trades blocked until owner enables NFO.",
        },
        {
            "id": "nifty_options_paper_v1",
            "label": "NIFTY Options V1 (PAPER Runtime — NFO Deferred)",
            "identity": "NIFTY Options V1 PAPER Runtime (live_paper_app.py)",
            "purpose": "PAPER lifecycle with deterministic risk guard & SQLite ledger.",
            "underlying": "NIFTY 50 Index / NFO Options (DEFERRED)",
            "timeframes": "1m, 5m",
            "scope": "NIFTY INDEX DATA ONLY (OPTIONS ACCESS: NOT ENABLED)",
            "limitations": "OPTIONS ACCESS: NOT ENABLED — NFO chain, IV/PCR & orders blocked.",
        },
        {
            "id": "l9_h01_orb",
            "label": "L9-H-01: Opening Range Breakout (5m Backtest)",
            "identity": "OpeningRangeBreakoutStrategy L9-H-01 (backtest/strategies.py)",
            "purpose": "5m breakout above/below 09:15-09:45 IST range (1.5R).",
            "underlying": "NIFTY 50 Index (Historical 5m Bars)",
            "timeframes": "5m",
            "scope": "HISTORICAL BACKTEST ONLY (NIFTY INDEX)",
            "limitations": "Offline research strategy; not wired to live execution.",
        },
        {
            "id": "l9_h02_vol_orb",
            "label": "L9-H-02: Volatility-Conditioned Breakout (5m Backtest)",
            "identity": "OpeningRangeBreakoutStrategy L9-H-02 (backtest/strategies.py)",
            "purpose": "ORB gated by 6-bar lookback range threshold (1.5R).",
            "underlying": "NIFTY 50 Index (Historical 5m Bars)",
            "timeframes": "5m",
            "scope": "HISTORICAL BACKTEST ONLY (NIFTY INDEX)",
            "limitations": "Offline research strategy; not wired to live execution.",
        },
        {
            "id": "l9_h03_fade",
            "label": "L9-H-03: Opening Range Fade (5m Backtest)",
            "identity": "OpeningRangeFadeStrategy L9-H-03 (backtest/strategies.py)",
            "purpose": "Mean-reversion fade on failed 5m opening range breakouts.",
            "underlying": "NIFTY 50 Index (Historical 5m Bars)",
            "timeframes": "5m",
            "scope": "HISTORICAL BACKTEST ONLY (NIFTY INDEX)",
            "limitations": "Offline research strategy; not wired to live execution.",
        },
        {
            "id": "l9_h04_afternoon",
            "label": "L9-H-04: Afternoon Range Breakout (5m Backtest)",
            "identity": "AfternoonRangeBreakoutStrategy L9-H-04 (backtest/strategies.py)",
            "purpose": "Afternoon session breakout on completed 5m NIFTY bars.",
            "underlying": "NIFTY 50 Index (Historical 5m Bars)",
            "timeframes": "5m",
            "scope": "HISTORICAL BACKTEST ONLY (NIFTY INDEX)",
            "limitations": "Offline research strategy; not wired to live execution.",
        },
    )

    def __init__(
        self,
        on_refresh: Callable[[], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh or (lambda: None)
        self._on_navigate = on_navigate or (lambda _s: None)
        self._last_paper: PaperWorkspaceSnapshot | None = None
        self._last_decision: TradeDecisionSnapshot | None = None
        self._last_dash: DashboardSnapshot | None = None
        self._last_intel: NiftyIntelligenceSnapshot | None = None
        self._last_perf: PerformanceSnapshot | None = None
        self._last_risk: RiskConfigSnapshot | None = None
        self._last_live_intel: dict | None = None
        self._all_params: list[tuple[str, str, str, str, str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Strategy Intelligence & Configuration Centre",
                "INDEX-ONLY DATA MODE • OPTIONS ACCESS: NOT ENABLED • Deterministic Python engine authority",
            )
        )

        # Strict Options-Access Boundary Strip
        strip = QHBoxLayout()
        strip.setSpacing(6)
        self.badge_opt = StatusBadge("OPTIONS ACCESS: NOT ENABLED", "AMBER")
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_opt_fn = StatusBadge("OPTIONS FUNCTIONALITY: DEFERRED", "AMBER")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        for b in (self.badge_opt, self.badge_scope, self.badge_opt_fn, self.badge_real):
            strip.addWidget(b)
        strip.addStretch(1)
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        strip.addWidget(self.btn_refresh)
        root.addLayout(strip)

        # Scrollable 6-Zone Body
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Row 1: Zone A (Strategy Overview) + Zone B (Active Strategy Profile)
        row1 = QSplitter(Qt.Orientation.Horizontal)
        row1.setHandleWidth(3)

        self.overview_panel = QorvexPanel("ZONE A • STRATEGY OVERVIEW", "NIFTY_INDEX_ONLY")
        sel_row = QHBoxLayout()
        sel_row.setSpacing(6)
        lbl_sel = QLabel("Pipeline:")
        lbl_sel.setObjectName("MutedText")
        self.pipeline_combo = QComboBox()
        for p in self._PIPELINES:
            self.pipeline_combo.addItem(p["label"], p["id"])
        self.pipeline_combo.currentIndexChanged.connect(self._on_selection_changed)
        sel_row.addWidget(lbl_sel)
        sel_row.addWidget(self.pipeline_combo, 1)
        self.overview_panel.body_layout.addLayout(sel_row)
        self.overview_matrix = KeyValueMatrix(columns=2)
        self.overview_panel.body_layout.addWidget(self.overview_matrix)
        row1.addWidget(self.overview_panel)

        self.active_panel = QorvexPanel("ZONE B • ACTIVE STRATEGY PROFILE", DATA_SOURCE_UNAVAILABLE)
        self.pipe_matrix = KeyValueMatrix(columns=1)
        self.active_panel.body_layout.addWidget(self.pipe_matrix)
        self.lbl_active = QLabel("Decision / Rationale: --")
        self.lbl_active.setObjectName("MonoValue")
        self.lbl_active.setWordWrap(True)
        self.active_panel.body_layout.addWidget(self.lbl_active)
        row1.addWidget(self.active_panel)
        row1.setSizes([660, 660])
        lay.addWidget(row1)

        # Row 2: Zone C (Strategy Logic & Decision Flow) + Zone D (Parameter Registry)
        row2 = QSplitter(Qt.Orientation.Horizontal)
        row2.setHandleWidth(3)

        self.flow_panel = QorvexPanel("ZONE C • STRATEGY LOGIC & DECISION FLOW", "INDEX_DECISION_PIPELINE")
        self.flow_table = InstitutionalTable(["Stage", "Component", "State", "Output / Rule"])
        self.flow_table.setMinimumHeight(170)
        self.flow_panel.body_layout.addWidget(self.flow_table, 1)
        self.lbl_flow_note = QLabel(
            "Signal Boundary: An index-qualified setup is NOT an executable options trade (OPTIONS ACCESS: NOT ENABLED)."
        )
        self.lbl_flow_note.setObjectName("MutedText")
        self.lbl_flow_note.setWordWrap(True)
        self.flow_panel.body_layout.addWidget(self.lbl_flow_note)
        row2.addWidget(self.flow_panel)

        self.param_panel = QorvexPanel("ZONE D • PARAMETER REGISTRY (READ-ONLY)", "ENGINE_CONFIG")
        pfilter_row = QHBoxLayout()
        pfilter_row.setSpacing(6)
        self.param_search = QLineEdit()
        self.param_search.setPlaceholderText("Filter parameters...")
        self.param_search.textChanged.connect(self._apply_param_filter)
        self.param_source_filter = QComboBox()
        self.param_source_filter.addItems(
            ["All Sources", "Decision Engine", "Intelligence & Freshness", "Owner Risk Profile", "Backtest Strategy"]
        )
        self.param_source_filter.currentIndexChanged.connect(self._apply_param_filter)
        pfilter_row.addWidget(self.param_search, 1)
        pfilter_row.addWidget(self.param_source_filter)
        self.param_panel.body_layout.addLayout(pfilter_row)
        self.param_table = InstitutionalTable(["Parameter", "Current", "Default", "Range", "Source", "Access"])
        self.param_table.setMinimumHeight(155)
        self.param_panel.body_layout.addWidget(self.param_table, 1)
        pnav_row = QHBoxLayout()
        pnav_row.setSpacing(6)
        self.btn_open_risk_cfg = QPushButton("Inspect Risk & Config ->")
        self.btn_open_risk_cfg.setObjectName("SecondaryBtn")
        self.btn_open_risk_cfg.clicked.connect(lambda: self._on_navigate("Risk & Configuration"))
        self.btn_open_trade_ws = QPushButton("Open Trading Workspace ->")
        self.btn_open_trade_ws.setObjectName("GhostBtn")
        self.btn_open_trade_ws.clicked.connect(lambda: self._on_navigate("Trading Workspace"))
        pnav_row.addWidget(self.btn_open_risk_cfg)
        pnav_row.addWidget(self.btn_open_trade_ws)
        pnav_row.addStretch(1)
        self.param_panel.body_layout.addLayout(pnav_row)
        row2.addWidget(self.param_panel)
        row2.setSizes([660, 660])
        lay.addWidget(row2, 1)

        # Row 3: Zone E (Strategy Performance) + Zone F (Strategy Validation & Dependencies)
        row3 = QSplitter(Qt.Orientation.Horizontal)
        row3.setHandleWidth(3)

        self.perf_panel = QorvexPanel("ZONE E • STRATEGY PERFORMANCE (SEPARATED RECORDS)", "GENUINE_RECORDS_ONLY")
        pcat_row = QHBoxLayout()
        pcat_row.setSpacing(6)
        self.perf_category_combo = QComboBox()
        self.perf_category_combo.addItems(
            [
                "Historical Index Analysis",
                "Historical Decision Validation",
                "PAPER Trading Results",
                "Live Trading Results",
            ]
        )
        self.perf_category_combo.currentIndexChanged.connect(self._render_perf_zone)
        self.perf_tf_combo = QComboBox()
        self.perf_tf_combo.addItems(["5m", "1m", "All"])
        self.perf_tf_combo.currentIndexChanged.connect(self._render_perf_zone)
        pcat_row.addWidget(self.perf_category_combo, 1)
        pcat_row.addWidget(self.perf_tf_combo)
        self.perf_panel.body_layout.addLayout(pcat_row)
        self.perf_matrix = KeyValueMatrix(columns=2)
        self.perf_panel.body_layout.addWidget(self.perf_matrix)
        self.lbl_perf_note = QLabel("Categories are strictly separated; metrics appear only when backed by genuine records.")
        self.lbl_perf_note.setObjectName("MutedText")
        self.lbl_perf_note.setWordWrap(True)
        self.perf_panel.body_layout.addWidget(self.lbl_perf_note)
        row3.addWidget(self.perf_panel)

        self.val_panel = QorvexPanel("ZONE F • STRATEGY VALIDATION & DEPENDENCIES", "PREFLIGHT_GATES")
        self.val_matrix = KeyValueMatrix(columns=2)
        self.val_panel.body_layout.addWidget(self.val_matrix)
        self.lbl_val_note = QLabel("OPTIONS ACCESS: NOT ENABLED • DATA SCOPE: NIFTY INDEX ONLY • OPTIONS FUNCTIONALITY: DEFERRED")
        self.lbl_val_note.setObjectName("MutedText")
        self.lbl_val_note.setWordWrap(True)
        self.val_panel.body_layout.addWidget(self.lbl_val_note)
        row3.addWidget(self.val_panel)
        row3.setSizes([660, 660])
        row3.setMinimumHeight(140)
        lay.addWidget(row3)

        self.strategy_intel_panel = StrategyIntelPanel()
        self.strategy_intel_panel.setMinimumHeight(260)
        lay.addWidget(self.strategy_intel_panel)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _selected_pipeline(self) -> dict[str, str]:
        idx = self.pipeline_combo.currentIndex()
        if 0 <= idx < len(self._PIPELINES):
            return self._PIPELINES[idx]
        return self._PIPELINES[0]

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        try:
            self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)

    def _on_selection_changed(self) -> None:
        if self._last_paper is not None:
            self.render(
                self._last_paper,
                decision=self._last_decision,
                dash=self._last_dash,
                intel=self._last_intel,
                perf=self._last_perf,
                risk=self._last_risk,
                live_intel=self._last_live_intel,
            )

    def _apply_param_filter(self) -> None:
        q = self.param_search.text().strip().lower()
        src_filter = self.param_source_filter.currentText()
        filtered = [
            row
            for row in self._all_params
            if (src_filter == "All Sources" or row[4] == src_filter)
            and (not q or any(q in cell.lower() for cell in row))
        ]
        self.param_table.set_rows(filtered)

    def _render_perf_zone(self) -> None:
        cat = self.perf_category_combo.currentText()
        tf = self.perf_tf_combo.currentText()
        dash = self._last_dash
        intel = self._last_intel
        dec = self._last_decision
        perf = self._last_perf

        if cat == "Historical Index Analysis":
            spot = intel.last_close if intel and intel.last_close else (dash.nifty_spot if dash and dash.nifty_spot else "UNAVAILABLE")
            c1m = (intel.last_1m_at if intel else None) or "UNAVAILABLE"
            c5m = (intel.last_5m_at if intel else None) or "UNAVAILABLE"
            bars_n = str(dash.persisted_candles) if dash and dash.persisted_candles is not None else "0"
            tf_detail = c1m if tf == "1m" else (c5m if tf == "5m" else f"1m={c1m} | 5m={c5m}")
            self.perf_matrix.set_entries(
                [
                    ("Category", "Historical Index Analysis (NIFTY 50)", None),
                    ("Scope / TF", f"Index {tf} (Bars: {bars_n})", "OK" if bars_n != "0" else "AMBER"),
                    ("Records", tf_detail, None),
                    ("Primary Metric", f"Spot {spot}", None),
                    ("Risk / Drawdown", "N/A (Observation Only)", None),
                    ("Status", "INDEX ONLY (OPTIONS NOT ENABLED)", "AMBER"),
                ]
            )
            self.lbl_perf_note.setText(
                "Shows persisted NIFTY index bar coverage only. Backtest strategy P&L requires running an offline backtest."
            )
        elif cat == "Historical Decision Validation":
            hist = list(dec.history) if dec and dec.history else []
            q_cnt = sum(1 for h in hist if h.final_decision == "QUALIFIED")
            h_cnt = sum(1 for h in hist if h.final_decision == "HOLD")
            r_cnt = sum(1 for h in hist if h.final_decision == "REJECTED")
            latest_id = hist[0].decision_id if hist else "NONE"
            self.perf_matrix.set_entries(
                [
                    ("Category", "Historical Decision Validation (Index)", None),
                    ("Scope / TF", f"Decisions: {len(hist)} (Q:{q_cnt} H:{h_cnt} R:{r_cnt})", "OK" if hist else "AMBER"),
                    ("Records", latest_id, None),
                    ("Primary Metric", hist[0].setup_classification if hist else "NONE", None),
                    ("Risk / Drawdown", _risk_budget_label(hist[0].risk_status) if hist else "NONE", None),
                    ("Status", "0 Executable Options (DEFERRED)", "AMBER"),
                ]
            )
            self.lbl_perf_note.setText(
                "Persisted NIFTY index decision evaluations only."
                if hist
                else "No historical decision validation records loaded in this session."
            )
        elif cat == "PAPER Trading Results":
            if perf is not None and perf.closed_trades > 0:
                self.perf_matrix.set_entries(
                    [
                        ("Category", "PAPER Trading Results (Closed)", None),
                        ("Scope / TF", f"Closed Trades: {perf.closed_trades}", "OK"),
                        ("Records", f"Win Rate {perf.win_rate} | PF {perf.profit_factor}", None),
                        ("Primary Metric", f"Net P&L {perf.total_net_pnl}", "OK" if not str(perf.total_net_pnl).startswith("-") else "CRIMSON"),
                        ("Risk / Drawdown", f"Max DD {perf.max_drawdown}", None),
                        ("Status", "GENUINE JOURNAL RECORDS", "OK"),
                    ]
                )
                self.lbl_perf_note.setText(f"Computed from {perf.closed_trades} genuine closed PAPER trade(s) in journal.")
            else:
                self.perf_matrix.set_entries(
                    [
                        ("Category", "PAPER Trading Results (Closed)", None),
                        ("Scope / TF", "Closed Trades: 0", "AMBER"),
                        ("Records", "Win Rate: UNAVAILABLE | PF: UNAVAILABLE", None),
                        ("Primary Metric", "Net P&L: 0.00", None),
                        ("Risk / Drawdown", "Max DD: UNAVAILABLE", None),
                        ("Status", "0 CLOSED TRADES", "AMBER"),
                    ]
                )
                self.lbl_perf_note.setText(
                    "0 closed PAPER trades recorded — win rate, profit factor, and drawdown remain unavailable."
                )
        else:
            self.perf_matrix.set_entries(
                [
                    ("Category", "Live Trading Results", "CRITICAL"),
                    ("Scope / TF", "REAL_EXECUTION_AVAILABLE = False", "CRITICAL"),
                    ("Records", "Live Trades: 0", None),
                    ("Primary Metric", "Live P&L: UNAVAILABLE", None),
                    ("Risk / Drawdown", "order_mutation_enabled = False", "CRITICAL"),
                    ("Status", "DISABLED (OPTIONS NOT ENABLED)", "CRITICAL"),
                ]
            )
            self.lbl_perf_note.setText("Live broker execution is disabled by safety gate and options access is not enabled.")

    def render(
        self,
        snap: PaperWorkspaceSnapshot,
        decision: TradeDecisionSnapshot | None = None,
        *,
        dash: DashboardSnapshot | None = None,
        intel: NiftyIntelligenceSnapshot | None = None,
        perf: PerformanceSnapshot | None = None,
        risk: RiskConfigSnapshot | None = None,
        live_intel: dict | None = None,
    ) -> None:
        self.strategy_intel_panel.render(live_intel)
        self._last_live_intel = live_intel
        self._last_paper = snap
        self._last_decision = decision
        self._last_dash = dash
        self._last_intel = intel
        self._last_perf = perf
        self._last_risk = risk

        pipe = self._selected_pipeline()
        cur_dec = decision.current if decision is not None else None
        eval_txt = (
            f"{cur_dec.setup_classification} / {cur_dec.final_decision}"
            if (cur_dec is not None and snap.evaluation_status in ("NONE", "NOT AVAILABLE", ""))
            else snap.evaluation_status
        )
        bias_txt = (
            cur_dec.market_bias
            if (cur_dec is not None and snap.sentiment_bias in ("NONE", "NOT AVAILABLE", ""))
            else snap.sentiment_bias
        )
        rat_txt = (
            cur_dec.explanation
            if (cur_dec is not None and snap.entry_rationale in ("NONE", "NOT AVAILABLE", "", "Attach a LivePaperApplication service to observe evaluations."))
            else snap.entry_rationale
        )

        # Zone A: Strategy Overview
        self.overview_panel.set_source(snap.data_source)
        self.overview_matrix.set_entries(
            [
                ("Available Pipelines", str(len(self._PIPELINES)), None),
                ("Current Pipeline", pipe["label"], None),
                ("Instrument Scope", "NIFTY INDEX DATA ONLY", "MOCK"),
                ("Execution Mode", snap.execution_mode, "MOCK"),
                ("Lifecycle Status", f"{snap.session_state} / {snap.lifecycle_phase}", snap.session_state),
                ("Evaluation Status", eval_txt, cur_dec.final_decision if cur_dec else None),
            ]
        )

        # Zone B: Active Strategy Profile
        self.active_panel.set_source(snap.data_source)
        self.pipe_matrix.set_entries(
            [
                ("Pipeline Identity", pipe["identity"], None),
                ("Strategy Purpose", pipe["purpose"], None),
                ("Underlying", pipe["underlying"], None),
                ("Timeframes", pipe["timeframes"], None),
                ("Lifecycle State", f"{snap.session_state} (Ctrl: {snap.controller_state})", snap.session_state),
                ("Evaluation Status", eval_txt, cur_dec.final_decision if cur_dec else None),
                ("Sentiment Bias", bias_txt, None),
                ("Hist. Qualified", _latest_historical_qualified(decision), None),
                ("Limitations", pipe["limitations"], "AMBER"),
            ]
        )
        for lbl_cell in self.pipe_matrix._cells.values():
            lbl_cell.setWordWrap(True)
        failed_txt = f" | Failed: {', '.join(cur_dec.failed_conditions)}" if (cur_dec and cur_dec.failed_conditions) else ""
        self.lbl_active.setText(f"Decision / Rationale: {rat_txt}{failed_txt}")

        # Zone C: Strategy Logic & Decision Flow
        self.flow_panel.set_source(getattr(decision, "source", None) or snap.data_source)
        if pipe["id"] in ("trade_decision_v1", "nifty_options_paper_v1"):
            f1m = intel.freshness_1m if intel else "UNAVAILABLE"
            f5m = intel.freshness_5m if intel else "UNAVAILABLE"
            trend_txt = (cur_dec.regime if cur_dec else None) or (intel.trend if intel else "UNAVAILABLE")
            mom_txt = intel.momentum if intel else "UNAVAILABLE"
            vol_txt = intel.volatility_pct if intel else "UNAVAILABLE"
            conf_txt = cur_dec.confirmation_status if cur_dec else "UNAVAILABLE"
            dec_txt = cur_dec.final_decision if cur_dec else "NONE"
            rsk_txt = _risk_budget_label(cur_dec.risk_status) if cur_dec else snap.risk_decision
            rsk_sum = cur_dec.risk_summary if cur_dec else snap.risk_reason
            flow_rows = [
                ("1. Market Data Validation", "ops_bars_reader.py", f"1m={f1m} / 5m={f5m}", "1m<=120s, 5m<=420s"),
                ("2. Market Regime Analysis", "nifty_intelligence.py", trend_txt, f"Regime/Trend={trend_txt}"),
                ("3. Sentiment Evaluation", "nifty_intelligence.py", bias_txt, f"Bias={bias_txt}"),
                ("4. Momentum Evaluation", "nifty_intelligence.py", mom_txt, f"Mom%={intel.momentum_pct if intel else 'N/A'}"),
                ("5. Volatility Evaluation", "trade_decision_engine.py", vol_txt, "Cap <= 0.50%"),
                ("6. Signal Qualification", "trade_decision_engine.py", conf_txt, f"Setup={cur_dec.setup_classification if cur_dec else 'NONE'}"),
                ("7. Trade Decision", "trade_decision_engine.py", dec_txt, cur_dec.explanation if cur_dec else "NONE"),
                ("8. Deterministic Risk", "evaluate_risk_constraints", rsk_txt, rsk_sum),
                ("9. Execution Eligibility", "execution_gate + NFO", "INDEX_ONLY_DEFERRED", "Options NOT enabled; REAL_EXEC=False"),
            ]
        else:
            flow_rows = [
                ("1. Session Bars", "backtest/data_loader.py", "5m NIFTY Index", "Completed IST session bars"),
                ("2. Opening Range", "backtest/strategies.py", "09:15-09:45 IST", "6 completed 5m bars"),
                ("3. Entry Window", "backtest/strategies.py", "09:45-14:00 IST", "Deterministic bar close check"),
                ("4. Stop / Target", "backtest/strategies.py", "1.5R", "Risk-reward ratio from OR"),
                ("5. Execution Eligibility", "Offline Backtest Only", "NOT_LIVE", "Research validation only"),
            ]
        self.flow_table.set_rows(flow_rows)

        # Zone D: Parameter Registry
        self._all_params = [
            ("MAX_INDEX_VOLATILITY_PCT", "0.50%", "0.50%", "(0, 0.50%]", "Decision Engine", "READ-ONLY"),
            ("MIN_CONFIRMATION_STRENGTH", "0.60", "0.60", "[0.60, 1.00]", "Decision Engine", "READ-ONLY"),
            ("FRESHNESS_THRESHOLD_1M", "120.0s", "120.0s", "> 0s", "Intelligence & Freshness", "READ-ONLY"),
            ("FRESHNESS_THRESHOLD_5M", "420.0s", "420.0s", "> 0s", "Intelligence & Freshness", "READ-ONLY"),
            ("SUPPORTED_TIMEFRAMES", "1m, 5m", "1m, 5m", "{1m, 5m}", "Intelligence & Freshness", "READ-ONLY"),
            ("Per-Trade Risk Limit", snap.per_trade_risk, "Owner Config", "> 0 (Owner-Approved)", "Owner Risk Profile", "READ-ONLY"),
            ("Daily Loss Ceiling", snap.daily_loss_ceiling, "Owner Config", "> 0 (Owner-Approved)", "Owner Risk Profile", "READ-ONLY"),
            ("Max Exposure", snap.max_exposure, "Owner Config", "> 0 (Owner-Approved)", "Owner Risk Profile", "READ-ONLY"),
            ("Active Risk Profile", snap.risk_profile_id, "UNCONFIRMED", "Confirmed=" + str(snap.risk_confirmed), "Owner Risk Profile", "READ-ONLY"),
            ("reward_to_risk", "1.5", "1.5", "> 0", "Backtest Strategy", "READ-ONLY"),
            ("entry_end_time", "14:00 IST", "14:00 IST", "09:45-15:15 IST", "Backtest Strategy", "READ-ONLY"),
        ]
        self._apply_param_filter()

        # Zone E: Strategy Performance
        self._render_perf_zone()

        # Zone F: Strategy Validation & Dependencies
        idx_avail = "AVAILABLE" if (dash and (dash.persisted_candles or 0) > 0) or (intel and intel.last_close) else "UNAVAILABLE"
        f1m_v = intel.freshness_1m if intel else "UNAVAILABLE"
        f5m_v = intel.freshness_5m if intel else "UNAVAILABLE"
        mkt_sess = dash.market_session_status if dash else "UNKNOWN"
        missing_deps = ["Zerodha NFO Options Access (Owner Authorization Required)"]
        if idx_avail == "UNAVAILABLE":
            missing_deps.append("Live NIFTY Index Bars")
        if f5m_v != "FRESH":
            missing_deps.append(f"Fresh 5m Bar ({f5m_v})")
        self.val_matrix.set_entries(
            [
                ("NIFTY Index Data", idx_avail, "OK" if idx_avail == "AVAILABLE" else "AMBER"),
                ("1m / 5m Freshness", f"1m={f1m_v} | 5m={f5m_v}", "OK" if (f1m_v == "FRESH" and f5m_v == "FRESH") else "AMBER"),
                ("Freshness Rule", "1m <= 120s, 5m <= 420s", None),
                ("Market Session", mkt_sess, "OPEN" if "OPEN" in mkt_sess else "NEUTRAL"),
                ("Risk Compatibility", f"Confirmed={snap.risk_confirmed} ({snap.risk_profile_id})", "OK" if snap.risk_confirmed else "AMBER"),
                ("Execution Gate", f"PAPER ONLY (Real={snap.real_execution_available}, Mut={snap.order_mutation_enabled})", "CRITICAL"),
                ("Options Access", "OPTIONS ACCESS: NOT ENABLED (DEFERRED)", "AMBER"),
                ("Missing Dependencies", "; ".join(missing_deps), "AMBER"),
                _historical_evidence_entry(decision),
            ]
        )
        for lbl_cell in self.val_matrix._cells.values():
            lbl_cell.setWordWrap(True)


class PositionsOrdersScreen(QWidget):
    """Screen 4: Positions & Orders | Trading Activity Centre (Read-Only)."""

    def __init__(
        self,
        on_refresh: Callable[[], None],
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh
        self._on_navigate = on_navigate or (lambda _s: None)
        self._last_snap: PositionsOrdersSnapshot | None = None
        self._last_dash: DashboardSnapshot | None = None
        self._last_paper: PaperWorkspaceSnapshot | None = None
        self._last_journal: TradeJournalSnapshot | None = None
        self._last_perf: PerformanceSnapshot | None = None
        self._filtered_positions: list[tuple[int, OpenPositionSummary]] = []
        self._filtered_orders: list[OrderRecordView] = []
        self._timeline_rows: list[tuple[str, str, str, str, str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Positions & Orders",
                "Read-only PAPER positions, order lifecycle & execution timeline • Broker order mutation disabled",
            )
        )

        # Strict Operating Boundary Strip + Refresh
        strip = QHBoxLayout()
        strip.setSpacing(6)
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_opt = StatusBadge("OPTIONS ACCESS: NOT ENABLED", "AMBER")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        self.badge_mut = StatusBadge("ORDER MUTATION: DISABLED", "CRITICAL")
        for b in (self.badge_scope, self.badge_opt, self.badge_real, self.badge_mut):
            strip.addWidget(b)
        strip.addStretch(1)
        self.lbl_refresh_state = QLabel("Telemetry ready (read-only)")
        self.lbl_refresh_state.setObjectName("MutedText")
        strip.addWidget(self.lbl_refresh_state)
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        strip.addWidget(self.btn_refresh)
        root.addLayout(strip)

        # Zone A: Position & Order Overview (6 Compact KPIs)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(6)
        self.kpi_open_pos = KpiCell("OPEN POSITIONS", "0", "PAPER / Simulated")
        self.kpi_pending_ord = KpiCell("PENDING ORDERS", "0", "Active queue")
        self.kpi_completed_ord = KpiCell("COMPLETED ORDERS", "0", "Filled / Closed / Rej")
        self.kpi_realised_pnl = KpiCell("REALISED P&L", "UNAVAILABLE", "Persisted journal")
        self.kpi_unrealised_pnl = KpiCell("UNREALISED P&L", "0.00 (FLAT)", "Mark-to-market")
        self.kpi_exposure = KpiCell("TOTAL EXPOSURE", "0.00 (FLAT)", "Notional PAPER")
        for k in (
            self.kpi_open_pos,
            self.kpi_pending_ord,
            self.kpi_completed_ord,
            self.kpi_realised_pnl,
            self.kpi_unrealised_pnl,
            self.kpi_exposure,
        ):
            kpi_row.addWidget(k, 1)
        root.addLayout(kpi_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Zone B: Positions Monitor
        self.pos_panel = QorvexPanel("ZONE B • POSITIONS MONITOR (PAPER / SIMULATED)", "READ_ONLY_LOCAL")
        pos_bar = QHBoxLayout()
        pos_bar.setSpacing(6)
        self.pos_search = QLineEdit()
        self.pos_search.setPlaceholderText("Search position symbol, side, or provenance...")
        self.pos_search.textChanged.connect(self._apply_pos_filter)
        self.lbl_pos_meta = QLabel("0 open PAPER positions (FLAT).")
        self.lbl_pos_meta.setObjectName("MonoValue")
        pos_bar.addWidget(self.pos_search, 1)
        pos_bar.addWidget(self.lbl_pos_meta)
        self.pos_panel.body_layout.addLayout(pos_bar)
        self.pos_table = InstitutionalTable(
            ("Instrument", "Pos ID", "Side", "Qty", "Entry", "Mark", "Stop", "Target", "uPnL", "Status", "Provenance")
        )
        self.pos_table.setSortingEnabled(True)
        self.pos_table.setMinimumHeight(115)
        self.pos_table.itemSelectionChanged.connect(self._on_pos_selected)
        self.pos_panel.body_layout.addWidget(self.pos_table)
        lay.addWidget(self.pos_panel)

        # Zone C: Order Lifecycle Blotter + Zone D: Selected Record Details
        mid_split = QSplitter(Qt.Orientation.Horizontal)
        mid_split.setHandleWidth(3)

        self.ord_panel = QorvexPanel("ZONE C • ORDER LIFECYCLE BLOTTER (PAPER vs BROKER)", "READ_ONLY_LOCAL")
        ord_bar = QHBoxLayout()
        ord_bar.setSpacing(6)
        self.ord_search = QLineEdit()
        self.ord_search.setPlaceholderText("Search order ID, instrument, reason...")
        self.ord_search.textChanged.connect(self._apply_ord_filter)
        self.ord_status_filter = QComboBox()
        self.ord_status_filter.addItems(["All Statuses", "Pending", "Filled", "Rejected / Failed", "Cancelled"])
        self.ord_status_filter.currentIndexChanged.connect(self._apply_ord_filter)
        self.ord_source_filter = QComboBox()
        self.ord_source_filter.addItems(["All Sources", "PAPER / Simulated", "Broker (Read-Only)"])
        self.ord_source_filter.currentIndexChanged.connect(self._apply_ord_filter)
        ord_bar.addWidget(self.ord_search, 1)
        ord_bar.addWidget(self.ord_status_filter)
        ord_bar.addWidget(self.ord_source_filter)
        self.ord_panel.body_layout.addLayout(ord_bar)
        self.ord_table = InstitutionalTable(
            ("Order ID", "Instrument", "Side", "Qty", "Type", "Req", "Fill", "Filled", "Rem", "Status", "Reason", "Session/TS", "Provenance")
        )
        self.ord_table.setSortingEnabled(True)
        self.ord_table.setMinimumHeight(175)
        self.ord_table.itemSelectionChanged.connect(self._on_ord_selected)
        self.ord_panel.body_layout.addWidget(self.ord_table, 1)
        self.lbl_ord_empty = QLabel("0 order lifecycle records persisted.")
        self.lbl_ord_empty.setObjectName("MutedText")
        self.ord_panel.body_layout.addWidget(self.lbl_ord_empty)
        mid_split.addWidget(self.ord_panel)

        self.det_panel = QorvexPanel("ZONE D • SELECTED RECORD DETAILS", "INSPECTOR")
        self.lbl_detail_title = QLabel("Select a position (Zone B) or order (Zone C) to inspect details.")
        self.lbl_detail_title.setObjectName("MonoValue")
        self.lbl_detail_title.setWordWrap(True)
        self.det_panel.body_layout.addWidget(self.lbl_detail_title)
        self.detail_matrix = KeyValueMatrix(columns=1)
        self.det_panel.body_layout.addWidget(self.detail_matrix)
        self.lbl_detail_extra = QLabel("No record selected.")
        self.lbl_detail_extra.setObjectName("MutedText")
        self.lbl_detail_extra.setWordWrap(True)
        self.det_panel.body_layout.addWidget(self.lbl_detail_extra)
        det_nav = QHBoxLayout()
        det_nav.setSpacing(6)
        self.btn_open_journal = QPushButton("Open Trade Journal ->")
        self.btn_open_journal.setObjectName("SecondaryBtn")
        self.btn_open_journal.clicked.connect(lambda: self._on_navigate("Trade Journal"))
        self.btn_open_trade_ws = QPushButton("Trading Workspace ->")
        self.btn_open_trade_ws.setObjectName("GhostBtn")
        self.btn_open_trade_ws.clicked.connect(lambda: self._on_navigate("Trading Workspace"))
        det_nav.addWidget(self.btn_open_journal)
        det_nav.addWidget(self.btn_open_trade_ws)
        det_nav.addStretch(1)
        self.det_panel.body_layout.addLayout(det_nav)
        mid_split.addWidget(self.det_panel)
        mid_split.setSizes([840, 480])
        lay.addWidget(mid_split, 1)

        # Zone E: Execution Event Timeline + Zone F: System & Data Integrity
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.timeline_panel = QorvexPanel("ZONE E • EXECUTION EVENT TIMELINE", "CHRONOLOGICAL")
        tl_bar = QHBoxLayout()
        tl_bar.setSpacing(6)
        self.timeline_filter = QComboBox()
        self.timeline_filter.addItems(["All Events", "Orders & Fills", "Rejections & Failures", "Journal Events"])
        self.timeline_filter.currentIndexChanged.connect(self._apply_timeline_filter)
        self.lbl_tl_count = QLabel("0 event(s)")
        self.lbl_tl_count.setObjectName("MutedText")
        tl_bar.addWidget(self.timeline_filter)
        tl_bar.addStretch(1)
        tl_bar.addWidget(self.lbl_tl_count)
        self.timeline_panel.body_layout.addLayout(tl_bar)
        self.timeline_table = InstitutionalTable(("Timestamp", "Event Type", "Trade / Order", "Description", "Status", "Provenance"))
        self.timeline_table.setSortingEnabled(True)
        self.timeline_table.setMinimumHeight(135)
        self.timeline_panel.body_layout.addWidget(self.timeline_table, 1)
        bot_split.addWidget(self.timeline_panel)

        self.integrity_panel = QorvexPanel("ZONE F • SYSTEM & DATA INTEGRITY", "SAFETY_BOUNDARY")
        self.integrity_matrix = KeyValueMatrix(columns=2)
        self.integrity_panel.body_layout.addWidget(self.integrity_matrix)
        self.lbl_integrity_note = QLabel("PAPER records only; real broker execution and order mutation remain disabled.")
        self.lbl_integrity_note.setObjectName("MutedText")
        self.lbl_integrity_note.setWordWrap(True)
        self.integrity_panel.body_layout.addWidget(self.lbl_integrity_note)
        bot_split.addWidget(self.integrity_panel)
        bot_split.setSizes([760, 560])
        lay.addWidget(bot_split)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        self.lbl_refresh_state.setText("Refreshing positions & orders...")
        try:
            self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)
        self.lbl_refresh_state.setText("Positions & orders refreshed.")

    @staticmethod
    def _is_broker_source(src: str) -> bool:
        low = (src or "").lower()
        return "broker" in low or "kite" in low or "live_order" in low

    def _apply_pos_filter(self) -> None:
        snap = self._last_snap
        if snap is None:
            return
        q = self.pos_search.text().strip().lower()
        self._filtered_positions = [
            (idx + 1, p)
            for idx, p in enumerate(snap.positions)
            if not q or q in p.symbol.lower() or q in p.side.lower() or q in p.data_source.lower()
        ]
        was_sort = self.pos_table.isSortingEnabled()
        self.pos_table.setSortingEnabled(False)
        self.pos_table.set_rows(
            [
                (
                    p.symbol,
                    f"POS-{pid}",
                    p.side,
                    str(p.quantity),
                    p.entry_price,
                    p.mark_price,
                    snap.stop_premium,
                    snap.target_premium,
                    p.unrealized_pnl,
                    "OPEN",
                    p.data_source,
                )
                for pid, p in self._filtered_positions
            ],
            numeric_cols={3, 4, 5, 6, 7, 8},
        )
        self.pos_table.setSortingEnabled(was_sort)
        if snap.error and not snap.positions:
            self.lbl_pos_meta.setText(f"UNAVAILABLE: {snap.error}")
        elif not snap.positions:
            self.lbl_pos_meta.setText("0 open PAPER positions (FLAT).")
        else:
            self.lbl_pos_meta.setText(
                f"{len(self._filtered_positions)}/{len(snap.positions)} open position(s) • Stop: {snap.stop_premium} | Target: {snap.target_premium}"
            )

    def _apply_ord_filter(self) -> None:
        snap = self._last_snap
        if snap is None:
            return
        q = self.ord_search.text().strip().lower()
        st_f = self.ord_status_filter.currentText()
        src_f = self.ord_source_filter.currentText()
        matched: list[OrderRecordView] = []
        for o in snap.orders:
            st_up = o.status.upper()
            if st_f == "Pending" and st_up not in ("PENDING", "OPEN", "SUBMITTED", "NEW", "PARTIALLY_FILLED"):
                continue
            if st_f == "Filled" and st_up not in ("FILLED", "COMPLETE", "COMPLETED"):
                continue
            if st_f == "Rejected / Failed" and st_up not in ("REJECTED", "FAILED", "REFUSED", "ERROR"):
                continue
            if st_f == "Cancelled" and st_up not in ("CANCELLED", "CANCELED"):
                continue
            is_brk = self._is_broker_source(o.data_source)
            if src_f == "PAPER / Simulated" and is_brk:
                continue
            if src_f == "Broker (Read-Only)" and not is_brk:
                continue
            if q and not (
                q in o.order_id.lower()
                or q in o.instrument.lower()
                or q in o.rejection_reason.lower()
                or q in o.status.lower()
                or q in o.data_source.lower()
            ):
                continue
            matched.append(o)
        self._filtered_orders = matched
        was_sort = self.ord_table.isSortingEnabled()
        self.ord_table.setSortingEnabled(False)
        self.ord_table.set_rows(
            [
                (
                    o.order_id,
                    o.instrument,
                    o.side,
                    str(o.quantity),
                    o.order_type,
                    o.requested_price,
                    o.average_fill_price,
                    str(o.filled_qty),
                    str(o.remaining_qty),
                    o.status,
                    o.rejection_reason,
                    o.trade_or_session_id or "N/A",
                    o.data_source,
                )
                for o in matched
            ],
            numeric_cols={3, 5, 6, 7, 8},
        )
        self.ord_table.setSortingEnabled(was_sort)
        if snap.error and not snap.orders:
            self.lbl_ord_empty.setText(f"UNAVAILABLE: {snap.error}")
        elif not snap.orders:
            self.lbl_ord_empty.setText("0 order lifecycle records persisted (Broker orders: NONE / REAL_EXECUTION_AVAILABLE=False).")
        else:
            self.lbl_ord_empty.setText(f"Showing {len(matched)} of {len(snap.orders)} persisted order record(s).")

    def _on_pos_selected(self) -> None:
        row = self.pos_table.currentRow()
        if row < 0 or self._last_snap is None:
            return
        sym_item = self.pos_table.item(row, 0)
        id_item = self.pos_table.item(row, 1)
        if id_item is None or sym_item is None:
            return
        pos_match = next((p for pid, p in self._filtered_positions if f"POS-{pid}" == id_item.text()), None)
        if pos_match is None:
            return
        self.lbl_detail_title.setText(f"Position {id_item.text()} • {pos_match.symbol} ({pos_match.side})")
        self.detail_matrix.set_entries(
            [
                ("Record Type", "Open PAPER Position", None),
                ("Entry Price / Time", f"{pos_match.entry_price} @ {self._last_snap.entry_time}", None),
                ("Quantity / Mark", f"{pos_match.quantity} @ {pos_match.mark_price}", None),
                ("Stop / Target", f"{self._last_snap.stop_premium} / {self._last_snap.target_premium}", None),
                ("Unrealised P&L", pos_match.unrealized_pnl, None),
                ("Exit Info", "OPEN (not closed)", None),
                ("Provenance", pos_match.data_source, None),
            ]
        )
        rationale = self._last_paper.entry_rationale if self._last_paper else "N/A"
        risk_txt = f"{self._last_paper.risk_decision} ({self._last_paper.risk_reason})" if self._last_paper else "N/A"
        self.lbl_detail_extra.setText(f"Rationale: {rationale}\nRisk Assessment: {risk_txt}")

    def _on_ord_selected(self) -> None:
        row = self.ord_table.currentRow()
        if row < 0:
            return
        oid_item = self.ord_table.item(row, 0)
        if oid_item is None:
            return
        ord_match = next((o for o in self._filtered_orders if o.order_id == oid_item.text()), None)
        if ord_match is None:
            return
        self.lbl_detail_title.setText(f"Order {ord_match.order_id} • {ord_match.instrument} ({ord_match.status})")
        self.detail_matrix.set_entries(
            [
                ("Record Type", "Broker Order" if self._is_broker_source(ord_match.data_source) else "PAPER / Simulated Order", None),
                ("Original Request", f"{ord_match.side} x{ord_match.quantity} {ord_match.order_type} @ {ord_match.requested_price}", None),
                ("Fill / Remaining", f"Avg {ord_match.average_fill_price} | Filled {ord_match.filled_qty} / Rem {ord_match.remaining_qty}", None),
                ("Status", ord_match.status, ord_match.status),
                ("Rejection / Failure", ord_match.rejection_reason or "NONE", "CRIMSON" if ord_match.rejection_reason not in ("", "NONE", "-") else None),
                ("Trade / Session", ord_match.trade_or_session_id or "NONE", None),
                ("Provenance", ord_match.data_source, None),
            ]
        )
        self.lbl_detail_extra.setText(
            f"Failure / Rejection Detail: {ord_match.rejection_reason or 'No rejection recorded.'}"
        )

    def _apply_timeline_filter(self) -> None:
        f = self.timeline_filter.currentText()
        rows = []
        for r in self._timeline_rows:
            ev_type, status = r[1].upper(), r[4].upper()
            if f == "Orders & Fills" and "ORDER" not in ev_type and "FILL" not in ev_type:
                continue
            if f == "Rejections & Failures" and status not in ("REJECTED", "FAILED", "REFUSED", "ERROR") and "REJECT" not in ev_type and "FAIL" not in ev_type:
                continue
            if f == "Journal Events" and "JOURNAL" not in ev_type and r[5] != "SQLITE_TRADE_JOURNAL":
                continue
            rows.append(r)
        was_sort = self.timeline_table.isSortingEnabled()
        self.timeline_table.setSortingEnabled(False)
        self.timeline_table.set_rows(rows)
        self.timeline_table.setSortingEnabled(was_sort)
        self.lbl_tl_count.setText(f"{len(rows)} event(s)")

    def render(
        self,
        snap: PositionsOrdersSnapshot,
        *,
        dash: DashboardSnapshot | None = None,
        paper: PaperWorkspaceSnapshot | None = None,
        journal: TradeJournalSnapshot | None = None,
        perf: PerformanceSnapshot | None = None,
    ) -> None:
        self._last_snap = snap
        self._last_dash = dash
        self._last_paper = paper
        self._last_journal = journal
        self._last_perf = perf

        self.pos_panel.set_source(snap.data_source)
        self.ord_panel.set_source(snap.data_source)

        # Zone A: Overview KPIs (strictly genuine records)
        pending_cnt = sum(1 for o in snap.orders if o.status.upper() in ("PENDING", "OPEN", "SUBMITTED", "NEW", "PARTIALLY_FILLED"))
        filled_cnt = sum(1 for o in snap.orders if o.status.upper() in ("FILLED", "COMPLETE", "COMPLETED"))
        rej_cnt = sum(1 for o in snap.orders if o.status.upper() in ("REJECTED", "FAILED", "REFUSED", "ERROR"))
        canc_cnt = sum(1 for o in snap.orders if o.status.upper() in ("CANCELLED", "CANCELED"))
        completed_cnt = filled_cnt + rej_cnt + canc_cnt

        self.kpi_open_pos.val.setText("UNAVAILABLE" if (snap.error and not snap.positions) else str(len(snap.positions)))
        self.kpi_pending_ord.val.setText(str(pending_cnt))
        self.kpi_completed_ord.val.setText(str(completed_cnt))
        self.kpi_completed_ord.sub.setText(f"Fill {filled_cnt} | Rej {rej_cnt} | Canc {canc_cnt}")

        realised_txt = "UNAVAILABLE"
        if perf is not None and not perf.error:
            realised_txt = f"{perf.total_net_pnl} ({perf.closed_trades} closed)"
        elif paper is not None and not paper.error:
            realised_txt = paper.realised_pnl
        self.kpi_realised_pnl.val.setText(realised_txt)

        if snap.error and not snap.positions:
            self.kpi_unrealised_pnl.val.setText("UNAVAILABLE")
            self.kpi_exposure.val.setText("UNAVAILABLE")
        elif not snap.positions:
            self.kpi_unrealised_pnl.val.setText("0.00 (FLAT)")
            self.kpi_exposure.val.setText("0.00 (FLAT)")
        else:
            upnl_sum = 0.0
            exp_sum = 0.0
            valid_marks = True
            for p in snap.positions:
                try:
                    upnl_sum += float(p.unrealized_pnl)
                    exp_sum += float(p.quantity) * float(p.mark_price)
                except (TypeError, ValueError):
                    valid_marks = False
                    break
            self.kpi_unrealised_pnl.val.setText(f"{upnl_sum:.2f}" if valid_marks else "UNAVAILABLE")
            self.kpi_exposure.val.setText(f"{exp_sum:.2f}" if valid_marks else "UNAVAILABLE")

        # Zone B & Zone C
        self._apply_pos_filter()
        self._apply_ord_filter()

        ref_ts = snap.refreshed_at.isoformat() if hasattr(snap.refreshed_at, "isoformat") else str(snap.refreshed_at)
        # Zone E: Execution Event Timeline
        tl: list[tuple[str, str, str, str, str, str]] = []
        for o in snap.orders:
            tl.append(
                (
                    o.trade_or_session_id or ref_ts,
                    "ORDER_LIFECYCLE",
                    o.order_id,
                    f"{o.side} x{o.quantity} {o.instrument} @ {o.requested_price} ({o.rejection_reason or 'OK'})",
                    o.status,
                    o.data_source,
                )
            )
        if journal is not None:
            for tr in journal.trades:
                for ev in tr.events:
                    tl.append(
                        (
                            str(ev.get("timestamp") or ev.get("at") or tr.entry_time),
                            str(ev.get("event_type") or ev.get("type") or "JOURNAL_EVENT"),
                            tr.trade_id,
                            str(ev.get("detail") or ev.get("reason") or f"{tr.instrument} {tr.outcome}"),
                            str(ev.get("status") or tr.outcome),
                            "SQLITE_TRADE_JOURNAL",
                        )
                    )
        tl.sort(key=lambda r: r[0], reverse=True)
        self._timeline_rows = tl
        self._apply_timeline_filter()

        # Zone F: System & Data Integrity
        eng_st = dash.trading_engine_status if dash else "UNKNOWN"
        pap_st = f"{paper.session_state} (Ctrl: {paper.controller_state})" if paper else "UNKNOWN"
        db_st = dash.persistence_health_state if dash else (journal.data_source if journal else "UNKNOWN")
        brk_st = dash.broker_connection_status if dash else "UNAVAILABLE"
        src_st = f"UNAVAILABLE ({snap.error})" if snap.error else snap.data_source
        self.integrity_matrix.set_entries(
            [
                ("Engine", eng_st, "OK" if "REMOTE" in eng_st else "AMBER"),
                ("PAPER State", pap_st, paper.session_state if paper else None),
                ("Journal / DB", db_st, "OK" if "HEALTHY" in db_st else "AMBER"),
                ("Latest Update", ref_ts, None),
                ("Data Source", src_st, "AMBER" if snap.error else "OK"),
                ("Broker Link", brk_st, "AMBER"),
                ("Real Execution", "DISABLED (False)", "CRITICAL"),
                ("Order Mutation", "DISABLED (False)", "CRITICAL"),
                *_m11_positions_rows(dash),
            ]
        )

    def focus_symbol(self, symbol: str) -> None:
        if not symbol:
            return
        for row in range(self.pos_table.rowCount()):
            item = self.pos_table.item(row, 0)
            if item is not None and item.text() == symbol:
                self.pos_table.selectRow(row)
                break


class TradeJournalScreen(QWidget):
    """Screen 5: Trade Journal | Institutional Trade Journal & Forensic Analysis Centre."""

    def __init__(
        self,
        on_refresh: Callable[[], None],
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh
        self._on_navigate = on_navigate or (lambda _s: None)
        self._trades: tuple[JournalTradeRecord, ...] = ()
        self._filtered_trades: list[JournalTradeRecord] = []
        self._last_snap: TradeJournalSnapshot | None = None
        self._last_perf: PerformanceSnapshot | None = None
        self._last_dash: DashboardSnapshot | None = None
        self._last_decision: TradeDecisionSnapshot | None = None
        self._last_intel: NiftyIntelligenceSnapshot | None = None
        self._selected_trade_id: str = ""
        self._timeline_rows: list[tuple[str, str, str, str, str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Trade Journal",
                "Institutional SQLite PAPER trade ledger, forensic inspector & lifecycle timeline • Read-only journal",
            )
        )

        # Strict Operating Boundary Strip + Refresh
        strip = QHBoxLayout()
        strip.setSpacing(6)
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_opt = StatusBadge("OPTIONS ACCESS: NOT ENABLED", "AMBER")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        self.badge_db = StatusBadge("JOURNAL: SQLITE READ-ONLY", "OK")
        for b in (self.badge_scope, self.badge_opt, self.badge_real, self.badge_db):
            strip.addWidget(b)
        strip.addStretch(1)
        self.lbl_refresh_state = QLabel("Journal telemetry ready")
        self.lbl_refresh_state.setObjectName("MutedText")
        strip.addWidget(self.lbl_refresh_state)
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        strip.addWidget(self.btn_refresh)
        root.addLayout(strip)

        # Zone A: Journal Overview (8 Compact KPIs)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(5)
        self.kpi_total = KpiCell("TOTAL TRADES", "0", "Persisted")
        self.kpi_closed = KpiCell("CLOSED", "0", "Settled PAPER")
        self.kpi_open = KpiCell("OPEN", "0", "Active PAPER")
        self.kpi_wins = KpiCell("WINNERS", "0", "Net > 0")
        self.kpi_losses = KpiCell("LOSERS", "0", "Net < 0")
        self.kpi_net_pnl = KpiCell("NET REALISED P&L", "0.00", "After charges")
        self.kpi_charges = KpiCell("TOTAL CHARGES", "0.00", "Fees & taxes")
        self.kpi_avg_pnl = KpiCell("AVG NET P&L", "UNAVAILABLE", "Per closed trade")
        for k in (
            self.kpi_total,
            self.kpi_closed,
            self.kpi_open,
            self.kpi_wins,
            self.kpi_losses,
            self.kpi_net_pnl,
            self.kpi_charges,
            self.kpi_avg_pnl,
        ):
            kpi_row.addWidget(k, 1)
        root.addLayout(kpi_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Top split: Zone B (Persisted Trade Ledger) + Zone C (Selected Trade Forensic Inspector)
        top_split = QSplitter(Qt.Orientation.Horizontal)
        top_split.setHandleWidth(3)

        self.panel = QorvexPanel("ZONE B • PERSISTED TRADE LEDGER (SQLITE)", "READ_ONLY_LOCAL")
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search Trade ID, Instrument, Outcome, Trace ID...")
        self.search_edit.textChanged.connect(self._apply_filter)
        self.date_filter_edit = QLineEdit()
        self.date_filter_edit.setPlaceholderText("Date YYYY-MM-DD")
        self.date_filter_edit.setFixedWidth(115)
        self.date_filter_edit.textChanged.connect(self._apply_filter)
        self.outcome_filter = QComboBox()
        self.outcome_filter.addItems(["All Outcomes", "WIN", "LOSS", "BREAKEVEN", "OPEN", "REJECTED / FAILED"])
        self.outcome_filter.currentIndexChanged.connect(self._apply_filter)
        self.state_filter = QComboBox()
        self.state_filter.addItems(["All States", "Closed Only", "Open Only"])
        self.state_filter.currentIndexChanged.connect(self._apply_filter)
        bar.addWidget(self.search_edit, 1)
        bar.addWidget(self.date_filter_edit)
        bar.addWidget(self.outcome_filter)
        bar.addWidget(self.state_filter)
        self.panel.body_layout.addLayout(bar)

        self.lbl_meta = QLabel("Journal: --")
        self.lbl_meta.setObjectName("MonoValue")
        self.panel.body_layout.addWidget(self.lbl_meta)

        self.table = InstitutionalTable(
            ("Trade ID", "Date / Time", "Instrument", "Dir", "Qty", "Entry", "Exit", "Gross", "Charges", "Net P&L", "Outcome", "Source")
        )
        self.table.setSortingEnabled(True)
        self.table.setMinimumHeight(210)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.panel.body_layout.addWidget(self.table, 1)
        top_split.addWidget(self.panel)

        self.det_panel = QorvexPanel("ZONE C • SELECTED TRADE FORENSIC INSPECTOR", "FORENSIC")
        self.forensic_matrix = KeyValueMatrix(columns=2)
        self.det_panel.body_layout.addWidget(self.forensic_matrix)
        self.lbl_detail = QLabel("Select a trade row to inspect identity, entry/exit analysis, financial breakdown, and risk.")
        self.lbl_detail.setObjectName("MonoValue")
        self.lbl_detail.setWordWrap(True)
        self.lbl_detail.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.det_panel.body_layout.addWidget(self.lbl_detail, 1)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.btn_open_pos_ord = QPushButton("Positions & Orders ->")
        self.btn_open_pos_ord.setObjectName("SecondaryBtn")
        self.btn_open_pos_ord.clicked.connect(lambda: self._on_navigate("Positions & Orders"))
        self.btn_open_perf = QPushButton("Performance ->")
        self.btn_open_perf.setObjectName("GhostBtn")
        self.btn_open_perf.clicked.connect(lambda: self._on_navigate("Performance"))
        nav_row.addWidget(self.btn_open_pos_ord)
        nav_row.addWidget(self.btn_open_perf)
        nav_row.addStretch(1)
        self.det_panel.body_layout.addLayout(nav_row)
        top_split.addWidget(self.det_panel)
        top_split.setSizes([820, 500])
        lay.addWidget(top_split, 1)

        # Bottom split: Zone D (Trade Lifecycle Timeline) + Zone E (Analytics) + Zone F (Integrity)
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.timeline_panel = QorvexPanel("ZONE D • TRADE LIFECYCLE TIMELINE", "CHRONOLOGICAL")
        tl_bar = QHBoxLayout()
        tl_bar.setSpacing(6)
        self.timeline_filter = QComboBox()
        self.timeline_filter.addItems(["All Events", "Selected Trade Only", "Rejections & Failures", "Entries & Exits"])
        self.timeline_filter.currentIndexChanged.connect(self._apply_timeline_filter)
        self.lbl_tl_count = QLabel("0 event(s)")
        self.lbl_tl_count.setObjectName("MutedText")
        tl_bar.addWidget(self.timeline_filter)
        tl_bar.addStretch(1)
        tl_bar.addWidget(self.lbl_tl_count)
        self.timeline_panel.body_layout.addLayout(tl_bar)
        self.timeline_table = InstitutionalTable(("Timestamp", "Event Type", "Description", "Trade ID", "State", "Provenance"))
        self.timeline_table.setSortingEnabled(True)
        self.timeline_table.setMinimumHeight(140)
        self.timeline_panel.body_layout.addWidget(self.timeline_table, 1)
        bot_split.addWidget(self.timeline_panel)

        self.analytics_panel = QorvexPanel("ZONE E • PERFORMANCE ANALYTICS (SEPARATED)", "GENUINE_RECORDS_ONLY")
        self.perf_scope_combo = QComboBox()
        self.perf_scope_combo.addItems(
            [
                "Actual PAPER Trading Results",
                "Historical Index Analysis",
                "Historical Decision Validation",
                "Live Broker Trading Results",
            ]
        )
        self.perf_scope_combo.currentIndexChanged.connect(self._render_analytics_zone)
        self.analytics_panel.body_layout.addWidget(self.perf_scope_combo)
        self.analytics_matrix = KeyValueMatrix(columns=1)
        self.analytics_panel.body_layout.addWidget(self.analytics_matrix)
        self.lbl_analytics_note = QLabel("Separated by dataset; metrics appear only when sufficient genuine records exist.")
        self.lbl_analytics_note.setObjectName("MutedText")
        self.lbl_analytics_note.setWordWrap(True)
        self.analytics_panel.body_layout.addWidget(self.lbl_analytics_note)
        bot_split.addWidget(self.analytics_panel)

        self.integrity_panel = QorvexPanel("ZONE F • JOURNAL INTEGRITY & RECONCILIATION", "SQLITE_AUDIT")
        self.integrity_matrix = KeyValueMatrix(columns=1)
        self.integrity_panel.body_layout.addWidget(self.integrity_matrix)
        bot_split.addWidget(self.integrity_panel)

        bot_split.setSizes([470, 460, 390])
        lay.addWidget(bot_split)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        self.lbl_refresh_state.setText("Refreshing SQLite journal...")
        try:
            self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)
        self.lbl_refresh_state.setText("Journal refreshed.")

    @staticmethod
    def _is_open_trade(t: JournalTradeRecord) -> bool:
        out_up = (t.outcome or "").upper()
        ex_up = (t.exit_time or "").upper()
        return out_up == "OPEN" or ex_up in ("", "NONE", "N/A", "OPEN")

    @staticmethod
    def _parse_float(val: str) -> float | None:
        try:
            return float(str(val).replace(",", "").strip())
        except (TypeError, ValueError):
            return None

    def render(
        self,
        snap: TradeJournalSnapshot,
        *,
        perf: PerformanceSnapshot | None = None,
        dash: DashboardSnapshot | None = None,
        decision: TradeDecisionSnapshot | None = None,
        intel: NiftyIntelligenceSnapshot | None = None,
    ) -> None:
        self._last_snap = snap
        self._last_perf = perf
        self._last_dash = dash
        self._last_decision = decision
        self._last_intel = intel
        self._trades = snap.trades
        self.panel.set_source("UNAVAILABLE" if snap.error else snap.data_source)

        # Zone A: Journal Overview KPIs
        if snap.error:
            self.kpi_total.val.setText("UNAVAILABLE")
            self.kpi_closed.val.setText("UNAVAILABLE")
            self.kpi_open.val.setText("UNAVAILABLE")
            self.kpi_wins.val.setText("UNAVAILABLE")
            self.kpi_losses.val.setText("UNAVAILABLE")
            self.kpi_net_pnl.val.setText("UNAVAILABLE")
            self.kpi_charges.val.setText("UNAVAILABLE")
            self.kpi_avg_pnl.val.setText("UNAVAILABLE")
            self.lbl_meta.setText(f"Journal ERROR: {snap.error} | Path: {snap.journal_path}")
        else:
            closed_list = [t for t in snap.trades if not self._is_open_trade(t)]
            open_list = [t for t in snap.trades if self._is_open_trade(t)]
            wins = [t for t in closed_list if (self._parse_float(t.net_pnl) or 0.0) > 0.0]
            losses = [t for t in closed_list if (self._parse_float(t.net_pnl) or 0.0) < 0.0]
            net_sum = sum((self._parse_float(t.net_pnl) or 0.0) for t in closed_list)
            chg_sum = sum((self._parse_float(t.charges) or 0.0) for t in snap.trades)

            self.kpi_total.val.setText(str(len(snap.trades)))
            self.kpi_closed.val.setText(str(len(closed_list)))
            self.kpi_open.val.setText(str(len(open_list)))
            self.kpi_wins.val.setText(str(len(wins)))
            self.kpi_losses.val.setText(str(len(losses)))
            self.kpi_net_pnl.val.setText(f"{net_sum:.2f}" if closed_list else "0.00")
            self.kpi_charges.val.setText(f"{chg_sum:.2f}" if snap.trades else "0.00")
            self.kpi_avg_pnl.val.setText(
                f"{(net_sum / len(closed_list)):.2f}" if closed_list else "UNAVAILABLE (0 closed)"
            )
            self.lbl_meta.setText(
                f"Journal: {snap.journal_path}  |  Trades: {len(snap.trades)} (Closed: {len(closed_list)}, Open: {len(open_list)})"
            )

        self._apply_filter()

        # Zone D: Lifecycle Timeline
        tl: list[tuple[str, str, str, str, str, str]] = []
        for t in snap.trades:
            for idx, ev in enumerate(t.events):
                if isinstance(ev, dict):
                    ts = str(ev.get("timestamp") or ev.get("at") or t.entry_time)
                    etype = str(ev.get("event_type") or ev.get("type") or "JOURNAL_EVENT")
                    desc = str(ev.get("detail") or ev.get("reason") or ev)
                    st = str(ev.get("status") or t.outcome)
                else:
                    raw = str(ev)
                    ts = t.entry_time if idx == 0 else (t.exit_time if t.exit_time not in ("", "NONE") else t.entry_time)
                    up = raw.upper()
                    if "REJECT" in up or "FAIL" in up or "ERROR" in up:
                        etype = "REJECTION_OR_FAILURE"
                        st = "FAILED"
                    elif "EXIT" in up or "CLOSE" in up:
                        etype = "EXIT_EVENT"
                        st = t.outcome
                    elif "ENTRY" in up or "OPEN" in up or "FILL" in up:
                        etype = "ENTRY_FILL"
                        st = "FILLED"
                    else:
                        etype = "LIFECYCLE_EVENT"
                        st = t.outcome
                    desc = raw
                tl.append((ts, etype, desc, t.trade_id, st, snap.data_source))
        tl.sort(key=lambda r: r[0], reverse=True)
        self._timeline_rows = tl
        self._apply_timeline_filter()

        # Zone E: Analytics
        self._render_analytics_zone()

        # Zone F: Integrity & Reconciliation
        jpath = Path(snap.journal_path) if snap.journal_path and snap.journal_path != "NONE" else None
        file_exists = bool(jpath and jpath.exists())
        db_health = "ERROR" if snap.error else ("HEALTHY" if file_exists else "MISSING_FILE")
        closed_n = sum(1 for t in snap.trades if not self._is_open_trade(t))
        open_n = len(snap.trades) - closed_n
        last_ev = tl[0][0] if tl else "NONE"
        ref_ts = snap.refreshed_at.isoformat() if hasattr(snap.refreshed_at, "isoformat") else str(snap.refreshed_at)
        self.integrity_matrix.set_entries(
            [
                ("DB Health", db_health, "CRITICAL" if db_health == "ERROR" else ("OK" if db_health == "HEALTHY" else "AMBER")),
                ("Journal File", "AVAILABLE" if file_exists else "MISSING", "OK" if file_exists else "AMBER"),
                ("Total Records", str(len(snap.trades)), None),
                ("Last Event", last_ev, None),
                ("Reconciliation", f"Open={open_n} | Closed={closed_n}", "OK" if open_n + closed_n == len(snap.trades) else "AMBER"),
                ("Provenance", snap.data_source, None),
                ("Latest Refresh", ref_ts, None),
                ("Real Execution", "DISABLED (False)", "CRITICAL"),
            ]
        )

    def _apply_filter(self) -> None:
        q = self.search_edit.text().strip().lower()
        df = self.date_filter_edit.text().strip().lower()
        out_f = self.outcome_filter.currentText()
        st_f = self.state_filter.currentText()

        matched: list[JournalTradeRecord] = []
        rows: list[tuple[str, ...]] = []
        src_lbl = self._last_snap.data_source if self._last_snap else "SQLITE_JOURNAL"
        for t in self._trades:
            is_open = self._is_open_trade(t)
            if st_f == "Closed Only" and is_open:
                continue
            if st_f == "Open Only" and not is_open:
                continue
            out_up = (t.outcome or "").upper()
            if out_f == "WIN" and out_up != "WIN":
                continue
            if out_f == "LOSS" and out_up != "LOSS":
                continue
            if out_f == "BREAKEVEN" and out_up not in ("BREAKEVEN", "FLAT", "EVEN"):
                continue
            if out_f == "OPEN" and not is_open:
                continue
            if out_f == "REJECTED / FAILED" and not any(k in out_up for k in ("REJECT", "FAIL", "ERROR")):
                continue
            if df and df not in (t.entry_time or "").lower() and df not in (t.exit_time or "").lower():
                continue
            hay = f"{t.trade_id} {t.instrument} {t.outcome} {t.trace_id} {t.session_id}".lower()
            if q and q not in hay:
                continue
            matched.append(t)
            rows.append(
                (
                    t.trade_id,
                    t.entry_time,
                    t.instrument,
                    t.direction,
                    str(t.quantity),
                    t.entry_price,
                    t.exit_price,
                    t.gross_pnl,
                    t.charges,
                    t.net_pnl,
                    t.outcome,
                    src_lbl,
                )
            )
        self._filtered_trades = matched
        was_sort = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.set_rows(rows, numeric_cols={4, 5, 6, 7, 8, 9})
        self.table.setSortingEnabled(was_sort)

    def _on_select(self) -> None:
        sel = self.table.selectedItems()
        if not sel:
            return
        tid = sel[0].text()
        rec = next((t for t in self._trades if t.trade_id == tid), None)
        if rec is None:
            return
        self._selected_trade_id = rec.trade_id
        self.forensic_matrix.set_entries(
            [
                ("Trade / Trace", f"{rec.trade_id} / {rec.trace_id}", None),
                ("Instrument / Dir", f"{rec.instrument} ({rec.direction} x{rec.quantity})", None),
                ("Entry -> Exit", f"{rec.entry_price} -> {rec.exit_price}", None),
                ("Gross / Charges", f"{rec.gross_pnl} / {rec.charges} (Slip: {rec.slippage})", None),
                ("Net P&L / Outcome", f"{rec.net_pnl} ({rec.outcome})", "OK" if (self._parse_float(rec.net_pnl) or 0) > 0 else ("CRIMSON" if (self._parse_float(rec.net_pnl) or 0) < 0 else None)),
                ("Risk Decision", rec.risk_decision, None),
            ]
        )
        ev_text = "\n".join(str(e) for e in rec.events) if rec.events else "No recorded events"
        self.lbl_detail.setText(
            f"Trade: {rec.trade_id} | Session: {rec.session_id} | Trace: {rec.trace_id}\n"
            f"Entry TS: {rec.entry_time} | Exit TS: {rec.exit_time} | Exit Reason: {rec.exit_reason}\n"
            f"Risk: {rec.risk_decision} | Slippage: {rec.slippage}\n"
            f"Entry Rationale: {rec.setup_rationale}\nEvents:\n{ev_text}"
        )
        if self.timeline_filter.currentText() == "Selected Trade Only":
            self._apply_timeline_filter()

    def _apply_timeline_filter(self) -> None:
        f = self.timeline_filter.currentText()
        rows = []
        for r in self._timeline_rows:
            etype, tid, st = r[1].upper(), r[3], r[4].upper()
            if f == "Selected Trade Only" and (not self._selected_trade_id or tid != self._selected_trade_id):
                continue
            if f == "Rejections & Failures" and "REJECT" not in etype and "FAIL" not in etype and st not in ("FAILED", "REJECTED", "ERROR"):
                continue
            if f == "Entries & Exits" and "ENTRY" not in etype and "EXIT" not in etype:
                continue
            rows.append(r)
        was_sort = self.timeline_table.isSortingEnabled()
        self.timeline_table.setSortingEnabled(False)
        self.timeline_table.set_rows(rows)
        self.timeline_table.setSortingEnabled(was_sort)
        self.lbl_tl_count.setText(f"{len(rows)} event(s)")

    def _render_analytics_zone(self) -> None:
        scope = self.perf_scope_combo.currentText()
        snap = self._last_snap
        perf = self._last_perf
        dec = self._last_decision
        intel = self._last_intel
        dash = self._last_dash

        if scope == "Actual PAPER Trading Results":
            closed = [t for t in (snap.trades if snap else ()) if not self._is_open_trade(t)]
            if not closed:
                self.analytics_matrix.set_entries(
                    [
                        ("Dataset", "Actual PAPER Trading Results", None),
                        ("Scope / Gate", "SQLite PAPER Journal (0 closed)", "AMBER"),
                        ("Win / Avg W-L", "UNAVAILABLE / UNAVAILABLE", None),
                        ("Largest W / L", "UNAVAILABLE / UNAVAILABLE", None),
                        ("Profit Factor", "UNAVAILABLE", None),
                        ("Max Drawdown", "UNAVAILABLE", None),
                    ]
                )
                self.lbl_analytics_note.setText("0 closed PAPER trades in SQLite journal; analytics unavailable.")
                return
            nets = [self._parse_float(t.net_pnl) or 0.0 for t in closed]
            wins = [x for x in nets if x > 0]
            losses = [x for x in nets if x < 0]
            win_rate = f"{(len(wins) / len(nets)) * 100:.1f}%"
            avg_w = f"{(sum(wins) / len(wins)):.2f}" if wins else "N/A"
            avg_l = f"{(sum(losses) / len(losses)):.2f}" if losses else "N/A"
            lg_w = f"{max(wins):.2f}" if wins else "0.00"
            lg_l = f"{min(losses):.2f}" if losses else "0.00"
            pf = perf.profit_factor if perf and perf.profit_factor else (f"{(sum(wins) / abs(sum(losses))):.2f}" if losses else "INF")
            dd = perf.max_drawdown if perf else "UNAVAILABLE"
            self.analytics_matrix.set_entries(
                [
                    ("Dataset", "Actual PAPER Trading Results", "OK"),
                    ("Scope / Gate", f"Closed Trades: {len(closed)}", "OK"),
                    ("Win / Avg W-L", f"{win_rate} | {avg_w} / {avg_l}", None),
                    ("Largest W / L", f"{lg_w} / {lg_l}", None),
                    ("Profit Factor", str(pf), None),
                    ("Max Drawdown", str(dd), None),
                ]
            )
            self.lbl_analytics_note.setText(f"Computed from {len(closed)} genuine closed PAPER trade(s).")
        elif scope == "Historical Index Analysis":
            bars_n = str(dash.persisted_candles) if dash and dash.persisted_candles is not None else "0"
            spot = intel.last_close if intel and intel.last_close else (dash.nifty_spot if dash else "UNAVAILABLE")
            self.analytics_matrix.set_entries(
                [
                    ("Dataset", "Historical Index Analysis (NIFTY 50)", "MOCK"),
                    ("Scope / Gate", f"Persisted Bars: {bars_n}", None),
                    ("Win / Avg W-L", f"Spot: {spot}", None),
                    ("Largest W / L", f"1m={intel.freshness_1m if intel else 'N/A'} | 5m={intel.freshness_5m if intel else 'N/A'}", None),
                    ("Profit Factor", f"Bias: {intel.bias if intel else 'UNAVAILABLE'}", None),
                    ("Max Drawdown", "0 Executed Trades (Analysis Only)", "AMBER"),
                ]
            )
            self.lbl_analytics_note.setText("Index market analysis is strictly separate from PAPER trade execution.")
        elif scope == "Historical Decision Validation":
            hist = list(dec.history) if dec and dec.history else []
            q_cnt = sum(1 for h in hist if h.final_decision == "QUALIFIED")
            self.analytics_matrix.set_entries(
                [
                    ("Dataset", "Historical Decision Validation", "MOCK"),
                    ("Scope / Gate", f"Evaluations: {len(hist)} | Qualified: {q_cnt}", None),
                    ("Win / Avg W-L", f"Latest: {hist[0].final_decision if hist else 'NONE'}", None),
                    ("Largest W / L", "Executable Options: 0 (DEFERRED)", "AMBER"),
                    ("Profit Factor", "0 Completed Trades (Validation Only)", "AMBER"),
                    ("Max Drawdown", "N/A", None),
                ]
            )
            self.lbl_analytics_note.setText("Decision qualification is never counted as a completed trade.")
        else:
            self.analytics_matrix.set_entries(
                [
                    ("Dataset", "Live Broker Trading Results", "CRITICAL"),
                    ("Scope / Gate", "REAL_EXECUTION_AVAILABLE = False", "CRITICAL"),
                    ("Win / Avg W-L", "order_mutation_enabled = False", "CRITICAL"),
                    ("Largest W / L", "OPTIONS ACCESS: NOT ENABLED", "AMBER"),
                    ("Profit Factor", "Live Trades: 0", None),
                    ("Max Drawdown", "UNAVAILABLE (LIVE DISABLED)", None),
                ]
            )
            self.lbl_analytics_note.setText("Live broker results remain unavailable until authorised broker integration exists.")

    def focus_trade(self, trade_id: str) -> None:
        if not trade_id:
            return
        self.search_edit.clear()
        self.date_filter_edit.clear()
        self.outcome_filter.setCurrentIndex(0)
        self.state_filter.setCurrentIndex(0)
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.text() == trade_id:
                self.table.selectRow(row)
                self._on_select()
                break


class PerformanceScreen(QWidget):
    """Screen 6: Performance Analytics | Quantitative Performance & Risk Analytics Centre."""

    def __init__(
        self,
        on_refresh: Callable[[], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh or (lambda: None)
        self._on_navigate = on_navigate or (lambda _s: None)
        self._last_snap: PerformanceSnapshot | None = None
        self._journal_path: Path | None = None
        self._last_journal: TradeJournalSnapshot | None = None
        self._last_decision: TradeDecisionSnapshot | None = None
        self._last_intel: NiftyIntelligenceSnapshot | None = None
        self._last_dash: DashboardSnapshot | None = None
        self._active_start: str = ""
        self._active_end: str = ""
        self._eq_points: list[float] = []
        self._dd_points: list[float] = []
        self._daily_dates: list[str] = []
        self._daily_pnls: list[float] = []
        self._daily_cum_pnls: list[float] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Performance Analytics",
                "Quantitative PAPER risk/return analytics & separated decision quality • Zero fabricated returns",
            )
        )

        # Boundary Strip + Dataset Selector + Date-Range Filter Bar
        flt_bar = QHBoxLayout()
        flt_bar.setSpacing(5)
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_opt = StatusBadge("OPTIONS: NOT ENABLED", "AMBER")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        flt_bar.addWidget(self.badge_scope)
        flt_bar.addWidget(self.badge_opt)
        flt_bar.addWidget(self.badge_real)

        self.dataset_combo = QComboBox()
        self.dataset_combo.addItems(
            [
                "Actual PAPER Trading Performance",
                "Historical Decision Validation",
                "Historical Index Analysis",
                "Live Broker Performance",
            ]
        )
        self.dataset_combo.currentIndexChanged.connect(self._on_dataset_changed)
        flt_bar.addWidget(self.dataset_combo)

        lbl_s = QLabel("From:")
        lbl_s.setObjectName("MutedText")
        self.start_date_edit = QLineEdit()
        self.start_date_edit.setPlaceholderText("YYYY-MM-DD")
        self.start_date_edit.setFixedWidth(96)
        lbl_e = QLabel("To:")
        lbl_e.setObjectName("MutedText")
        self.end_date_edit = QLineEdit()
        self.end_date_edit.setPlaceholderText("YYYY-MM-DD")
        self.end_date_edit.setFixedWidth(96)
        self.btn_apply_range = QPushButton("Apply Range")
        self.btn_apply_range.setObjectName("PrimaryGoldBtn")
        self.btn_apply_range.clicked.connect(self._apply_date_filter)
        self.btn_all_time = QPushButton("All Time")
        self.btn_all_time.setObjectName("GhostBtn")
        self.btn_all_time.clicked.connect(self._reset_date_filter)
        self.btn_fit_charts = QPushButton("Fit Charts")
        self.btn_fit_charts.setObjectName("SecondaryBtn")
        self.btn_fit_charts.clicked.connect(self._fit_charts)
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        flt_bar.addWidget(lbl_s)
        flt_bar.addWidget(self.start_date_edit)
        flt_bar.addWidget(lbl_e)
        flt_bar.addWidget(self.end_date_edit)
        flt_bar.addWidget(self.btn_apply_range)
        flt_bar.addWidget(self.btn_all_time)
        flt_bar.addWidget(self.btn_fit_charts)
        flt_bar.addWidget(self.btn_refresh)
        root.addLayout(flt_bar)

        self.lbl_range_status = QLabel("Scope: All-time persisted PAPER trades")
        self.lbl_range_status.setObjectName("MonoValue")
        root.addWidget(self.lbl_range_status)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Zone A: Performance Scorecard
        self.sum_panel = QorvexPanel("ZONE A • PERFORMANCE SCORECARD", "READ_ONLY_LOCAL")
        self.perf_matrix = KeyValueMatrix(columns=4)
        self.sum_panel.body_layout.addWidget(self.perf_matrix)
        lay.addWidget(self.sum_panel)

        # Zone B: Equity & Drawdown Analytics
        charts_split = QSplitter(Qt.Orientation.Horizontal)
        charts_split.setHandleWidth(3)

        self.eq_panel = QorvexPanel("ZONE B • EQUITY & DRAWDOWN CURVE (PAPER ONLY)", "READ_ONLY_LOCAL")
        eq_top = QHBoxLayout()
        eq_top.setSpacing(6)
        self.eq_mode_combo = QComboBox()
        self.eq_mode_combo.addItems(["Cumulative Net P&L (Equity)", "Drawdown Curve"])
        self.eq_mode_combo.currentIndexChanged.connect(self._update_charts_view)
        eq_top.addWidget(self.eq_mode_combo)
        eq_top.addStretch(1)
        self.eq_panel.body_layout.addLayout(eq_top)
        self.eq_chart = FinancialLineChart("NO CLOSED PAPER TRADES IN SQLITE JOURNAL", show_zero_line=True)
        self.eq_chart.setMinimumHeight(185)
        self.eq_panel.body_layout.addWidget(self.eq_chart, 1)
        charts_split.addWidget(self.eq_panel)

        self.bar_panel = QorvexPanel("ZONE B • DAILY NET & CUMULATIVE P&L (IST)", "READ_ONLY_LOCAL")
        bar_top = QHBoxLayout()
        bar_top.setSpacing(6)
        self.daily_mode_combo = QComboBox()
        self.daily_mode_combo.addItems(["Daily Net P&L (IST)", "Daily Cumulative Net P&L (IST)"])
        self.daily_mode_combo.currentIndexChanged.connect(self._update_charts_view)
        bar_top.addWidget(self.daily_mode_combo)
        bar_top.addStretch(1)
        self.bar_panel.body_layout.addLayout(bar_top)
        self.daily_chart = FinancialBarChart("NO CLOSED PAPER TRADES BY IST DATE")
        self.daily_chart.setMinimumHeight(185)
        self.bar_panel.body_layout.addWidget(self.daily_chart, 1)
        charts_split.addWidget(self.bar_panel)
        charts_split.setSizes([660, 660])
        lay.addWidget(charts_split, 1)

        # Bottom Row: Zone C (Trade Stats) + Zone D (Market Condition) + Zone E (Decision Quality) + Zone F (Integrity)
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.stats_panel = QorvexPanel("ZONE C • TRADE STATISTICS", "CLOSED_PAPER_ONLY")
        self.stats_matrix = KeyValueMatrix(columns=1)
        self.stats_panel.body_layout.addWidget(self.stats_matrix)
        bot_split.addWidget(self.stats_panel)

        self.cond_panel = QorvexPanel("ZONE D • MARKET CONDITION ANALYSIS", "TRADE_TIME_CONTEXT")
        self.cond_matrix = KeyValueMatrix(columns=1)
        self.cond_panel.body_layout.addWidget(self.cond_matrix)
        bot_split.addWidget(self.cond_panel)

        self.dec_panel = QorvexPanel("ZONE E • DECISION QUALITY (SEPARATED)", "INDEX_EVALUATIONS")
        self.dec_matrix = KeyValueMatrix(columns=1)
        self.dec_panel.body_layout.addWidget(self.dec_matrix)
        bot_split.addWidget(self.dec_panel)

        self.integrity_panel = QorvexPanel("ZONE F • PERFORMANCE INTEGRITY", "AUDIT_RECONCILIATION")
        self.integrity_matrix = KeyValueMatrix(columns=1)
        self.integrity_panel.body_layout.addWidget(self.integrity_matrix)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)
        self.btn_open_journal = QPushButton("Trade Journal ->")
        self.btn_open_journal.setObjectName("SecondaryBtn")
        self.btn_open_journal.clicked.connect(lambda: self._on_navigate("Trade Journal"))
        self.btn_open_strategies = QPushButton("Strategies ->")
        self.btn_open_strategies.setObjectName("GhostBtn")
        self.btn_open_strategies.clicked.connect(lambda: self._on_navigate("Strategies"))
        nav_row.addWidget(self.btn_open_journal)
        nav_row.addWidget(self.btn_open_strategies)
        self.integrity_panel.body_layout.addLayout(nav_row)
        bot_split.addWidget(self.integrity_panel)

        bot_split.setSizes([330, 330, 330, 330])
        lay.addWidget(bot_split)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        try:
            self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)

    def _fit_charts(self) -> None:
        self.eq_chart.fit_view()
        if hasattr(self.daily_chart, "plot_widget"):
            self.daily_chart.plot_widget.enableAutoRange()

    def _on_dataset_changed(self) -> None:
        if self._last_snap is not None:
            self.render(
                self._last_snap,
                self._journal_path,
                journal=self._last_journal,
                decision=self._last_decision,
                intel=self._last_intel,
                dash=self._last_dash,
            )

    def _apply_date_filter(self) -> None:
        self._active_start = self.start_date_edit.text().strip()
        self._active_end = self.end_date_edit.text().strip()
        if self._last_snap is not None:
            self.render(
                self._last_snap,
                self._journal_path,
                journal=self._last_journal,
                decision=self._last_decision,
                intel=self._last_intel,
                dash=self._last_dash,
            )

    def _reset_date_filter(self) -> None:
        self._active_start = ""
        self._active_end = ""
        self.start_date_edit.clear()
        self.end_date_edit.clear()
        if self._last_snap is not None:
            self.render(
                self._last_snap,
                self._journal_path,
                journal=self._last_journal,
                decision=self._last_decision,
                intel=self._last_intel,
                dash=self._last_dash,
            )

    @staticmethod
    def _compute_drawdown_series(eq_points: list[float]) -> list[float]:
        peak = 0.0
        dd: list[float] = []
        for v in eq_points:
            if v > peak:
                peak = v
            dd.append(v - peak)
        return dd

    @staticmethod
    def _compute_cumulative(vals: list[float]) -> list[float]:
        acc = 0.0
        out: list[float] = []
        for v in vals:
            acc += v
            out.append(acc)
        return out

    def _update_charts_view(self) -> None:
        ds = self.dataset_combo.currentText()
        if ds != "Actual PAPER Trading Performance":
            self.eq_chart.set_series([], label="PAPER Equity Only", color=QORVEX_COLORS["muted"])
            self.daily_chart.set_bars([], dates=[], label="PAPER Daily P&L Only")
            return
        if self.eq_mode_combo.currentText() == "Drawdown Curve":
            self.eq_chart.set_series(self._dd_points, label="Drawdown", color=QORVEX_COLORS["crimson"])
        else:
            color = QORVEX_COLORS["emerald"] if (self._eq_points and self._eq_points[-1] >= 0) else QORVEX_COLORS["crimson"]
            self.eq_chart.set_series(self._eq_points, label="PAPER Equity", color=color)

        if self.daily_mode_combo.currentText() == "Daily Cumulative Net P&L (IST)":
            self.daily_chart.set_bars(self._daily_cum_pnls, dates=self._daily_dates, label="Daily Cumulative P&L (IST)")
        else:
            self.daily_chart.set_bars(self._daily_pnls, dates=self._daily_dates, label="Daily Net P&L (IST)")

    @staticmethod
    def _parse_dt(ts: str) -> datetime | None:
        try:
            return datetime.fromisoformat(ts)
        except Exception:  # noqa: BLE001
            return None

    def render(
        self,
        snap: PerformanceSnapshot,
        journal_path: Path | None,
        *,
        journal: TradeJournalSnapshot | None = None,
        decision: TradeDecisionSnapshot | None = None,
        intel: NiftyIntelligenceSnapshot | None = None,
        dash: DashboardSnapshot | None = None,
    ) -> None:
        self._last_snap = snap
        self._journal_path = journal_path
        self._last_journal = journal
        self._last_decision = decision
        self._last_intel = intel
        self._last_dash = dash

        active_snap = snap
        eq_points: list[float] = []
        daily_dates: list[str] = []
        daily_pnls: list[float] = []

        if self._active_start or self._active_end:
            f_snap, eq_points, daily_dates, daily_pnls, err = load_filtered_performance_analytics(
                journal_path,
                start_date=self._active_start,
                end_date=self._active_end,
            )
            if err:
                self.lbl_range_status.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                self.lbl_range_status.setText(f"[INVALID_RANGE] {err}")
                return
            if f_snap is not None:
                active_snap = f_snap
                if f_snap.closed_trades == 0:
                    self.lbl_range_status.setStyleSheet(f"color: {QORVEX_COLORS['amber']};")
                    self.lbl_range_status.setText(f"[EMPTY_RANGE] No closed PAPER trades in {f_snap.period_label}")
                else:
                    self.lbl_range_status.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
                    self.lbl_range_status.setText(f"Filtered: {f_snap.closed_trades} trades ({f_snap.period_label})")
        else:
            eq_points, daily_dates, daily_pnls = load_analytics_series(journal_path)
            self.lbl_range_status.setStyleSheet(f"color: {QORVEX_COLORS['muted']};")
            self.lbl_range_status.setText("Scope: All-time persisted PAPER trades")

        self._eq_points = list(eq_points)
        self._dd_points = self._compute_drawdown_series(self._eq_points)
        self._daily_dates = list(daily_dates)
        self._daily_pnls = list(daily_pnls)
        self._daily_cum_pnls = self._compute_cumulative(self._daily_pnls)

        ds = self.dataset_combo.currentText()
        self.sum_panel.set_source(active_snap.data_source)

        # Zone A: Scorecard (strictly separated by dataset)
        if ds == "Actual PAPER Trading Performance":
            has_trades = active_snap.closed_trades > 0
            self.perf_matrix.set_entries(
                [
                    ("Closed Trades", str(active_snap.closed_trades), None),
                    ("Wins / Losses", f"{active_snap.winning_trades} / {active_snap.losing_trades}", None),
                    ("Win Rate", active_snap.win_rate if has_trades else "UNAVAILABLE (0 closed)", None),
                    ("Gross P&L", active_snap.total_gross_pnl, None),
                    ("Charges", active_snap.total_charges, None),
                    ("Net P&L", active_snap.total_net_pnl, "OK" if has_trades and not str(active_snap.total_net_pnl).startswith("-") else None),
                    ("Profit Factor", active_snap.profit_factor if has_trades else "UNAVAILABLE", None),
                    ("Avg Win", active_snap.average_win if has_trades else "UNAVAILABLE", "OK" if has_trades else None),
                    ("Avg Loss", active_snap.average_loss if has_trades else "UNAVAILABLE", "CRIMSON" if has_trades else None),
                    ("Max Drawdown", active_snap.max_drawdown if has_trades else "UNAVAILABLE", "AMBER" if has_trades else None),
                    ("Period", active_snap.period_label, None),
                    ("Scope", active_snap.mode, "PAPER"),
                ]
            )
        elif ds == "Historical Decision Validation":
            hist = list(decision.history) if decision and decision.history else []
            q_n = sum(1 for h in hist if h.final_decision == "QUALIFIED")
            h_n = sum(1 for h in hist if h.final_decision == "HOLD")
            r_n = sum(1 for h in hist if h.final_decision == "REJECTED")
            self.perf_matrix.set_entries(
                [
                    ("Closed Trades", "0 (Decision Only)", "AMBER"),
                    ("Wins / Losses", "N/A", None),
                    ("Win Rate", "N/A (Not Executed)", None),
                    ("Gross P&L", "UNAVAILABLE", None),
                    ("Charges", "UNAVAILABLE", None),
                    ("Net P&L", "UNAVAILABLE", None),
                    ("Profit Factor", "N/A", None),
                    ("Avg Win", f"Qualified: {q_n}", "OK"),
                    ("Avg Loss", f"HOLD: {h_n} | REJ: {r_n}", "AMBER"),
                    ("Max Drawdown", "N/A", None),
                    ("Period", "Decision History", None),
                    ("Scope", "HISTORICAL_DECISION", "MOCK"),
                ]
            )
        elif ds == "Historical Index Analysis":
            bars_n = str(dash.persisted_candles) if dash and dash.persisted_candles is not None else "0"
            spot = intel.last_close if intel and intel.last_close else (dash.nifty_spot if dash else "UNAVAILABLE")
            self.perf_matrix.set_entries(
                [
                    ("Closed Trades", "0 (Index Only)", "AMBER"),
                    ("Wins / Losses", "N/A", None),
                    ("Win Rate", "N/A", None),
                    ("Gross P&L", "UNAVAILABLE", None),
                    ("Charges", "UNAVAILABLE", None),
                    ("Net P&L", "UNAVAILABLE", None),
                    ("Profit Factor", "N/A", None),
                    ("Avg Win", f"Bars: {bars_n}", None),
                    ("Avg Loss", f"Spot: {spot}", None),
                    ("Max Drawdown", "N/A", None),
                    ("Period", "NIFTY 50 Index", None),
                    ("Scope", "INDEX_ANALYSIS_ONLY", "MOCK"),
                ]
            )
        else:
            self.perf_matrix.set_entries(
                [
                    ("Closed Trades", "0 (Live Disabled)", "CRITICAL"),
                    ("Wins / Losses", "UNAVAILABLE", None),
                    ("Win Rate", "UNAVAILABLE", None),
                    ("Gross P&L", "UNAVAILABLE", None),
                    ("Charges", "UNAVAILABLE", None),
                    ("Net P&L", "UNAVAILABLE", None),
                    ("Profit Factor", "UNAVAILABLE", None),
                    ("Avg Win", "UNAVAILABLE", None),
                    ("Avg Loss", "UNAVAILABLE", None),
                    ("Max Drawdown", "UNAVAILABLE", None),
                    ("Period", "LIVE_DISABLED", "CRITICAL"),
                    ("Scope", "REAL_EXEC_FALSE", "CRITICAL"),
                ]
            )

        # Zone B: Update Charts
        self._update_charts_view()

        # Zone C: Trade Statistics (from genuine closed PAPER trades)
        closed_recs: list[JournalTradeRecord] = []
        if journal is not None:
            for t in journal.trades:
                if (t.outcome or "").upper() != "OPEN" and (t.exit_time or "").upper() not in ("", "NONE", "N/A"):
                    closed_recs.append(t)
        if active_snap.closed_trades <= 0:
            self.stats_matrix.set_entries(
                [
                    ("Largest W / L", "UNAVAILABLE / UNAVAILABLE", None),
                    ("Avg Hold Time", "UNAVAILABLE (0 closed)", None),
                    ("Max Consec W / L", "UNAVAILABLE / UNAVAILABLE", None),
                    ("Avg Charges", "UNAVAILABLE", None),
                    ("Gross vs Net", f"{active_snap.total_gross_pnl} vs {active_snap.total_net_pnl}", None),
                    ("Distribution", "0 closed trades", "AMBER"),
                ]
            )
        else:
            max_cw, max_cl, cw, cl = 0, 0, 0, 0
            hold_mins: list[float] = []
            for t in closed_recs:
                try:
                    n = float(t.net_pnl)
                except (TypeError, ValueError):
                    n = 0.0
                if n > 0:
                    cw += 1
                    cl = 0
                    max_cw = max(max_cw, cw)
                elif n < 0:
                    cl += 1
                    cw = 0
                    max_cl = max(max_cl, cl)
                dt_in = self._parse_dt(t.entry_time)
                dt_out = self._parse_dt(t.exit_time)
                if dt_in is not None and dt_out is not None:
                    hold_mins.append(max(0.0, (dt_out - dt_in).total_seconds() / 60.0))
            avg_hold = f"{(sum(hold_mins) / len(hold_mins)):.1f} min" if hold_mins else "UNAVAILABLE"
            try:
                avg_chg = f"{(float(active_snap.total_charges) / active_snap.closed_trades):.2f}"
            except (TypeError, ValueError):
                avg_chg = "UNAVAILABLE"
            consec_txt = f"{max_cw} / {max_cl}" if closed_recs else "UNAVAILABLE"
            self.stats_matrix.set_entries(
                [
                    ("Largest W / L", f"{active_snap.largest_winner} / {active_snap.largest_loser}", None),
                    ("Avg Hold Time", avg_hold, None),
                    ("Max Consec W / L", consec_txt, None),
                    ("Avg Charges", avg_chg, None),
                    ("Gross vs Net", f"{active_snap.total_gross_pnl} vs {active_snap.total_net_pnl}", None),
                    ("Distribution", f"W:{active_snap.winning_trades} L:{active_snap.losing_trades} E:{active_snap.breakeven_trades}", "OK"),
                ]
            )

        # Zone D: Market Condition Analysis (recorded trade-time context only)
        if not closed_recs:
            self.cond_matrix.set_entries(
                [
                    ("Sample Size (n)", "0 closed trades", "AMBER"),
                    ("Direction Mix", "UNAVAILABLE", None),
                    ("Regime at Entry", "UNAVAILABLE (no trades)", None),
                    ("Volatility / Mom", "UNAVAILABLE (not persisted)", None),
                    ("Sessions / Dates", f"{len(daily_dates)} date(s)", None),
                    ("Inference Policy", "No live-market back-inference", None),
                ]
            )
        else:
            buy_n = sum(1 for t in closed_recs if t.direction.upper() in ("BUY", "LONG"))
            sell_n = len(closed_recs) - buy_n
            sess_n = len({t.session_id for t in closed_recs if t.session_id})
            self.cond_matrix.set_entries(
                [
                    ("Sample Size (n)", str(len(closed_recs)), "OK"),
                    ("Direction Mix", f"LONG/BUY={buy_n} | SHORT/SELL={sell_n}", None),
                    ("Regime at Entry", "UNAVAILABLE (not in SQLite row)", None),
                    ("Volatility / Mom", "UNAVAILABLE (not in SQLite row)", None),
                    ("Sessions / Dates", f"{sess_n} session(s) / {len(daily_dates)} date(s)", None),
                    ("Inference Policy", "Trade-time records only", None),
                ]
            )

        # Zone E: Decision Quality Analytics (separated from P&L)
        hist = list(decision.history) if decision and decision.history else []
        q_cnt = sum(1 for h in hist if h.final_decision == "QUALIFIED")
        w_cnt = sum(1 for h in hist if h.final_decision in ("HOLD", "WAIT"))
        r_cnt = sum(1 for h in hist if h.final_decision == "REJECTED")
        stale_cnt = sum(1 for h in hist if any("stale" in f.lower() for f in h.failed_conditions))
        top_fail = hist[0].failed_conditions[0] if (hist and hist[0].failed_conditions) else "NONE"
        self.dec_matrix.set_entries(
            [
                ("Evaluations", str(len(hist)), None),
                ("Qual / Wait / Rej", f"{q_cnt} / {w_cnt} / {r_cnt}", None),
                ("Latest Fail", top_fail, "AMBER" if top_fail != "NONE" else None),
                ("Freshness Fails", str(stale_cnt), "AMBER" if stale_cnt > 0 else None),
                ("Signal != Trade", "Excluded from PAPER P&L", "MOCK"),
                ("Options Exec", "NOT ENABLED (DEFERRED)", "AMBER"),
            ]
        )

        # Zone F: Performance Integrity
        ref_ts = active_snap.refreshed_at.isoformat() if hasattr(active_snap.refreshed_at, "isoformat") else str(active_snap.refreshed_at)
        self.integrity_matrix.set_entries(
            [
                ("Active Dataset", ds, None),
                ("Data Source", active_snap.data_source, None),
                ("Records", f"{active_snap.closed_trades} closed (excl open: {active_snap.open_trades_excluded})", None),
                ("Date Coverage", active_snap.period_label, None),
                ("Methodology", "Net = Gross - Charges; DD = Peak-Trough", None),
                ("Last Update", ref_ts, None),
                ("Missing / Error", active_snap.error or "NONE", "CRITICAL" if active_snap.error else None),
                ("Safety Gate", "REAL_EXEC=False | MUT=False", "CRITICAL"),
            ]
        )


class RiskConfigScreen(QWidget):
    """Screen 7: Risk & Configuration | Institutional Risk Governance & Configuration Centre."""

    _PARAM_META: dict[str, tuple[str, str, str]] = {
        "max_exposure": ("Capital & Exposure", "INR", "Maximum total capital exposure across open positions"),
        "per_trade_risk": ("Trade Risk", "INR", "Maximum capital risked per individual trade"),
        "daily_loss_ceiling": ("Daily Risk Limits", "INR", "Maximum realised+unrealised daily loss ceiling"),
        "max_trades_per_day": ("Daily Risk Limits", "trades", "Maximum admitted trades per IST session"),
        "max_open_positions": ("Position Constraints", "positions", "Maximum concurrent open positions"),
        "max_spread_pct": ("Market Data Constraints", "%", "Maximum allowed bid-ask spread percentage"),
        "min_volume": ("Market Data Constraints", "contracts", "Minimum contract volume threshold"),
        "max_quote_age_seconds": ("Market Data Constraints", "sec", "Maximum allowed quote staleness"),
        "max_metadata_age_days": ("Execution Constraints", "days", "Maximum instrument metadata age"),
    }

    def __init__(
        self,
        send_command: Callable[[DeskCommand], DeskCommandResult],
        on_refresh: Callable[[], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._send_command = send_command
        self._on_refresh = on_refresh
        self._on_navigate = on_navigate or (lambda _s: None)
        self._last_snap: RiskConfigSnapshot | None = None
        self._last_paper: PaperWorkspaceSnapshot | None = None
        self._last_dash: DashboardSnapshot | None = None
        self._draft_inputs: dict[str, QLineEdit] = {}
        self._field_status_labels: dict[str, QLabel] = {}
        self._draft_loaded_key: tuple[str, tuple[tuple[str, str], ...]] | None = None
        self._registry_rows: list[tuple[str, str, str, str, str, str, str, str, str]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Risk & Configuration",
                "Owner-approved deterministic risk governance & draft editor • config/operator/desk_config.json",
            )
        )

        # Strict Boundary Strip + Refresh + Navigation
        strip = QHBoxLayout()
        strip.setSpacing(6)
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_opt = StatusBadge("OPTIONS ACCESS: NOT ENABLED", "AMBER")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        self.badge_mut = StatusBadge("SILENT MUTATION: DISABLED", "OK")
        for b in (self.badge_scope, self.badge_opt, self.badge_real, self.badge_mut):
            strip.addWidget(b)
        strip.addStretch(1)
        self.btn_open_trade_ws = QPushButton("Trading Workspace ->")
        self.btn_open_trade_ws.setObjectName("GhostBtn")
        self.btn_open_trade_ws.clicked.connect(lambda: self._on_navigate("Trading Workspace"))
        self.btn_open_strategies = QPushButton("Strategies ->")
        self.btn_open_strategies.setObjectName("GhostBtn")
        self.btn_open_strategies.clicked.connect(lambda: self._on_navigate("Strategies"))
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        strip.addWidget(self.btn_open_trade_ws)
        strip.addWidget(self.btn_open_strategies)
        strip.addWidget(self.btn_refresh)
        root.addLayout(strip)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Zone A: Owner-Approved Risk Policy Overview
        self.policy_panel = QorvexPanel("ZONE A • OWNER-APPROVED RISK POLICY (AUTHORITATIVE)", "READ_ONLY_LOCAL")
        self.lbl_meta = QLabel("Config: --")
        self.lbl_meta.setObjectName("MonoValue")
        self.policy_panel.body_layout.addWidget(self.lbl_meta)
        self.policy_matrix = KeyValueMatrix(columns=3)
        self.policy_panel.body_layout.addWidget(self.policy_matrix)
        lay.addWidget(self.policy_panel)

        # Middle Split: Zone B (Risk Parameter Registry) + Zone C (Draft Configuration Editor)
        mid_split = QSplitter(Qt.Orientation.Horizontal)
        mid_split.setHandleWidth(3)

        self.panel = QorvexPanel("ZONE B • RISK PARAMETER REGISTRY", "READ_ONLY_LOCAL")
        reg_bar = QHBoxLayout()
        reg_bar.setSpacing(6)
        self.param_search = QLineEdit()
        self.param_search.setPlaceholderText("Search risk parameter or description...")
        self.param_search.textChanged.connect(self._apply_registry_filter)
        self.param_cat_filter = QComboBox()
        self.param_cat_filter.addItems(
            [
                "All Categories",
                "Capital & Exposure",
                "Trade Risk",
                "Daily Risk Limits",
                "Position Constraints",
                "Market Data Constraints",
                "Execution Constraints",
                "Cost Assumptions",
            ]
        )
        self.param_cat_filter.currentIndexChanged.connect(self._apply_registry_filter)
        reg_bar.addWidget(self.param_search, 1)
        reg_bar.addWidget(self.param_cat_filter)
        self.panel.body_layout.addLayout(reg_bar)

        self.table = InstitutionalTable(
            ("Parameter", "Approved", "Draft", "Unit", "Description", "Source", "Status", "Access")
        )
        self.table.setSortingEnabled(True)
        self.table.setMinimumHeight(210)
        self.panel.body_layout.addWidget(self.table, 1)
        mid_split.addWidget(self.panel)

        self.gov_panel = QorvexPanel("ZONE C • DRAFT CONFIGURATION EDITOR (NON-ACTIVATING)", "DRAFT_SANDBOX")
        self.lbl_unsaved = QLabel("Draft matches owner-approved policy (no unsaved changes).")
        self.lbl_unsaved.setObjectName("MutedText")
        self.lbl_unsaved.setWordWrap(True)
        self.gov_panel.body_layout.addWidget(self.lbl_unsaved)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)
        for idx, field in enumerate(RISK_SETTING_FIELDS):
            _, unit, desc = self._PARAM_META.get(field, ("Risk", "", field))
            lbl = QLabel(f"{field} ({unit})")
            lbl.setObjectName("MutedText")
            lbl.setToolTip(desc)
            edit = QLineEdit()
            edit.setFixedHeight(22)
            edit.setToolTip(desc)
            edit.textChanged.connect(self._on_draft_text_changed)
            st_lbl = QLabel("MATCH")
            st_lbl.setObjectName("MutedText")
            st_lbl.setMinimumWidth(85)
            grid.addWidget(lbl, idx, 0)
            grid.addWidget(edit, idx, 1)
            grid.addWidget(st_lbl, idx, 2)
            self._draft_inputs[field] = edit
            self._field_status_labels[field] = st_lbl
        self.gov_panel.body_layout.addLayout(grid)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(5)
        self.btn_validate = QPushButton("Validate Draft")
        self.btn_validate.setObjectName("SecondaryBtn")
        self.btn_validate.setToolTip("Validate draft against schema and bounds without saving or activating.")
        self.btn_validate.clicked.connect(self._validate)
        self.btn_save = QPushButton("Save Draft")
        self.btn_save.setObjectName("PrimaryGoldBtn")
        self.btn_save.setToolTip("Save validated draft to draft storage (never overwrites approved desk_config.json).")
        self.btn_save.clicked.connect(self._save_draft)
        self.btn_reset_draft = QPushButton("Reset Draft")
        self.btn_reset_draft.setObjectName("GhostBtn")
        self.btn_reset_draft.setToolTip("Revert draft inputs to current owner-approved values.")
        self.btn_reset_draft.clicked.connect(self._reset_draft)
        self.btn_confirm = QPushButton("Confirm / Activate Profile")
        self.btn_confirm.setObjectName("SecondaryBtn")
        self.btn_confirm.setToolTip(
            "Explicit owner runtime confirmation required before Start PAPER. Does not start PAPER or real execution."
        )
        self.btn_confirm.clicked.connect(self._confirm_profile)
        btn_row.addWidget(self.btn_validate)
        btn_row.addWidget(self.btn_save)
        btn_row.addWidget(self.btn_reset_draft)
        btn_row.addWidget(self.btn_confirm)
        self.gov_panel.body_layout.addLayout(btn_row)

        self.lbl_res = QLabel("")
        self.lbl_res.setObjectName("MonoValue")
        self.lbl_res.setWordWrap(True)
        self.gov_panel.body_layout.addWidget(self.lbl_res)
        mid_split.addWidget(self.gov_panel)
        mid_split.setSizes([720, 600])
        lay.addWidget(mid_split, 1)

        # Bottom Split: Zone D (Validation & Preflight) + Zone E (Runtime Risk Authority) + Zone F (Governance & Audit)
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.val_panel = QorvexPanel("ZONE D • RISK VALIDATION & PREFLIGHT", "PREFLIGHT")
        self.val_matrix = KeyValueMatrix(columns=1)
        self.val_panel.body_layout.addWidget(self.val_matrix)
        bot_split.addWidget(self.val_panel)

        self.runtime_panel = QorvexPanel("ZONE E • RUNTIME RISK AUTHORITY", "RUNTIME_STATE")
        self.runtime_matrix = KeyValueMatrix(columns=1)
        self.runtime_panel.body_layout.addWidget(self.runtime_matrix)
        self.lbl_authority_diff = QLabel(
            "1) Approved (desk_config.json) != 2) Saved Draft (SAVED_UNCONFIRMED) != 3) Runtime Confirmed (session gate)."
        )
        self.lbl_authority_diff.setObjectName("MutedText")
        self.lbl_authority_diff.setWordWrap(True)
        self.runtime_panel.body_layout.addWidget(self.lbl_authority_diff)
        bot_split.addWidget(self.runtime_panel)

        self.audit_panel = QorvexPanel("ZONE F • GOVERNANCE & AUDIT", "PROVENANCE")
        self.gov_matrix = KeyValueMatrix(columns=1)
        self.audit_panel.body_layout.addWidget(self.gov_matrix)
        bot_split.addWidget(self.audit_panel)

        bot_split.setSizes([440, 440, 440])
        lay.addWidget(bot_split)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        try:
            if callable(self._on_refresh):
                self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)

    def _set_action_busy(self, busy: bool) -> None:
        for b in (self.btn_validate, self.btn_save, self.btn_reset_draft, self.btn_confirm):
            b.setEnabled(not busy)

    def _reset_draft(self) -> None:
        if self._last_snap is None:
            return
        for field, edit in self._draft_inputs.items():
            val = self._last_snap.settings.get(field)
            edit.setText("" if val is None else str(val))
        self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['muted']};")
        self.lbl_res.setText("Draft inputs reset to approved values.")

    def _on_draft_text_changed(self) -> None:
        self._refresh_draft_diff()
        self._rebuild_registry_rows()

    def _refresh_draft_diff(self) -> tuple[int, list[str]]:
        snap = self._last_snap
        modified = 0
        local_errs: list[str] = []
        bounds = dict((snap.raw_payload or {}).get("risk_bounds") or {}) if snap else {}
        vals: dict[str, float] = {}
        for field, edit in self._draft_inputs.items():
            st_lbl = self._field_status_labels[field]
            raw = edit.text().strip()
            approved_val = str(snap.settings.get(field, "")) if snap and snap.settings else ""
            if raw == "":
                local_errs.append(f"{field}: missing")
                st_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                st_lbl.setText("MISSING")
                continue
            try:
                num = float(raw)
                vals[field] = num
                if num <= 0:
                    raise ValueError("must be > 0")
                b = bounds.get(field)
                if isinstance(b, (list, tuple)) and len(b) == 2:
                    lo, hi = float(b[0]), float(b[1])
                    if num < lo or num > hi:
                        local_errs.append(f"{field}: {raw} not in [{b[0]}, {b[1]}]")
                        st_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                        st_lbl.setText(f"OUT [{b[0]}..{b[1]}]")
                        continue
            except ValueError:
                local_errs.append(f"{field}: invalid numeric '{raw}'")
                st_lbl.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                st_lbl.setText("INVALID")
                continue

            if raw != approved_val:
                modified += 1
                st_lbl.setStyleSheet(f"color: {QORVEX_COLORS['gold']}; font-weight: 700;")
                st_lbl.setText(f"MOD ({approved_val})")
            else:
                st_lbl.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
                st_lbl.setText("MATCH")

        if "per_trade_risk" in vals and "daily_loss_ceiling" in vals and vals["per_trade_risk"] > vals["daily_loss_ceiling"]:
            local_errs.append("per_trade_risk > daily_loss_ceiling")
        if "daily_loss_ceiling" in vals and "max_exposure" in vals and vals["daily_loss_ceiling"] > vals["max_exposure"]:
            local_errs.append("daily_loss_ceiling > max_exposure")

        if local_errs:
            self.lbl_unsaved.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_unsaved.setText(f"Draft errors ({len(local_errs)}): {'; '.join(local_errs[:3])}")
        elif modified > 0:
            self.lbl_unsaved.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
            self.lbl_unsaved.setText(f"{modified} unsaved draft modification(s) relative to owner-approved policy.")
        else:
            self.lbl_unsaved.setStyleSheet(f"color: {QORVEX_COLORS['muted']};")
            self.lbl_unsaved.setText("Draft matches owner-approved policy (no unsaved changes).")
        return modified, local_errs

    def _build_draft_payload(self) -> dict | None:
        if self._last_snap is None:
            self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_res.setText("[UNAVAILABLE] No risk configuration snapshot loaded.")
            return None
        if not self._last_snap.loaded and self._last_snap.error:
            self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_res.setText(f"[LOAD_ERROR] {self._last_snap.error}")
            return None
        if not isinstance(self._last_snap.raw_payload, dict) or not self._last_snap.raw_payload:
            return {}
        payload = dict(self._last_snap.raw_payload)
        rs = dict(payload.get("risk_settings") or {})
        for field, edit in self._draft_inputs.items():
            raw_val = edit.text().strip()
            if raw_val != "":
                rs[field] = raw_val
            else:
                rs.pop(field, None)
        payload["risk_settings"] = rs
        return payload

    def _validate(self) -> None:
        payload = self._build_draft_payload()
        if payload is None:
            return
        self._set_action_busy(True)
        self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_res.setText("Validating risk draft...")
        try:
            res = self._send_command(DeskCommand(action="validate_risk_draft", payload=payload))
        except Exception as exc:  # noqa: BLE001
            self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_res.setText(f"[ERROR] Validation failed: {exc}")
            return
        finally:
            self._set_action_busy(False)
        color = QORVEX_COLORS["emerald"] if res.accepted else QORVEX_COLORS["crimson"]
        self.lbl_res.setStyleSheet(f"color: {color};")
        self.lbl_res.setText(f"[{res.status}] {res.message}")

    def _save_draft(self) -> None:
        payload = self._build_draft_payload()
        if payload is None:
            return
        self._set_action_busy(True)
        self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_res.setText("Validating and saving risk draft...")
        try:
            val_res = self._send_command(DeskCommand(action="validate_risk_draft", payload=payload))
            if not val_res.accepted:
                self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
                self.lbl_res.setText(f"[{val_res.status}] {val_res.message}")
                return
            res = self._send_command(DeskCommand(action="paper_save_risk_profile", payload=payload))
        except Exception as exc:  # noqa: BLE001
            self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_res.setText(f"[ERROR] Save draft failed: {exc}")
            return
        finally:
            self._set_action_busy(False)
        color = QORVEX_COLORS["emerald"] if res.accepted else QORVEX_COLORS["crimson"]
        self.lbl_res.setStyleSheet(f"color: {color};")
        self.lbl_res.setText(f"[{res.status}] {res.message}")
        if res.accepted:
            self._draft_loaded_key = None
            if callable(self._on_refresh):
                self._on_refresh()

    def _confirm_profile(self) -> None:
        self._set_action_busy(True)
        self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_res.setText("Confirming active risk profile...")
        try:
            res = self._send_command(DeskCommand(action="paper_confirm_risk"))
        except Exception as exc:  # noqa: BLE001
            self.lbl_res.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_res.setText(f"[ERROR] Confirm failed: {exc}")
            return
        finally:
            self._set_action_busy(False)
        color = QORVEX_COLORS["emerald"] if res.accepted else QORVEX_COLORS["crimson"]
        self.lbl_res.setStyleSheet(f"color: {color};")
        self.lbl_res.setText(f"[{res.status}] {res.message}")
        if callable(self._on_refresh):
            self._on_refresh()

    def _rebuild_registry_rows(self) -> None:
        snap = self._last_snap
        if snap is None:
            return
        raw = snap.raw_payload or {}
        costs = dict(raw.get("cost_per_lot") or {})
        src = snap.config_path or "config/operator/desk_config.json"
        rows: list[tuple[str, str, str, str, str, str, str, str, str]] = []
        for field in RISK_SETTING_FIELDS:
            cat, unit, desc = self._PARAM_META.get(field, ("Risk", "", field))
            app_val = str(snap.settings.get(field, "UNAVAILABLE"))
            dr_val = self._draft_inputs[field].text().strip() if field in self._draft_inputs else app_val
            st = self._field_status_labels[field].text() if field in self._field_status_labels else "VALID"
            st_lbl = "VALID" if st == "MATCH" else ("MODIFIED" if st.startswith("MOD") else st)
            rows.append((cat, field, app_val, dr_val or "MISSING", unit, desc, src, st_lbl, "DRAFT-EDITABLE"))
        rows.append(("Cost Assumptions", "transaction_costs", str(costs.get("transaction_costs", "UNAVAILABLE")), "-", "INR/lot", "Assumed transaction cost per lot", src, "VALID" if "transaction_costs" in costs else "UNAVAILABLE", "READ-ONLY"))
        rows.append(("Cost Assumptions", "slippage", str(costs.get("slippage", "UNAVAILABLE")), "-", "INR/lot", "Assumed slippage per lot", src, "VALID" if "slippage" in costs else "UNAVAILABLE", "READ-ONLY"))
        self._registry_rows = rows
        self._apply_registry_filter()

    def _apply_registry_filter(self) -> None:
        q = self.param_search.text().strip().lower()
        cat_f = self.param_cat_filter.currentText()
        out = [
            r[1:]
            for r in self._registry_rows
            if (cat_f == "All Categories" or r[0] == cat_f)
            and (not q or q in r[1].lower() or q in r[5].lower() or q in r[0].lower())
        ]
        was_sort = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.set_rows(out, numeric_cols={1, 2})
        self.table.setSortingEnabled(was_sort)

    def render(
        self,
        snap: RiskConfigSnapshot,
        *,
        paper: PaperWorkspaceSnapshot | None = None,
        dash: DashboardSnapshot | None = None,
    ) -> None:
        self._last_snap = snap
        self._last_paper = paper
        self._last_dash = dash
        self.panel.set_source(snap.data_source)
        self.policy_panel.set_source(snap.data_source)

        raw = snap.raw_payload or {}
        costs = dict(raw.get("cost_per_lot") or {})
        prof_id = str(raw.get("risk_profile_id") or "UNAVAILABLE")
        app_at = str(raw.get("risk_profile_approved_at") or "UNAVAILABLE")
        fp = "UNAVAILABLE"
        if isinstance(raw, dict) and raw:
            try:
                from src.desk_ops.risk_profile import fingerprint_profile

                fp = fingerprint_profile(raw)
            except Exception:  # noqa: BLE001
                fp = "UNAVAILABLE"

        self.lbl_meta.setText(
            f"Config: {snap.config_path} | Environment: {snap.environment} | owner_approved={snap.owner_approved}"
        )

        # Zone A: Owner-Approved Risk Policy
        self.policy_matrix.set_entries(
            [
                ("Profile ID", prof_id, "OK" if snap.owner_approved else "AMBER"),
                ("Owner Approved", str(snap.owner_approved), "OK" if snap.owner_approved else "CRITICAL"),
                ("Fingerprint", fp[:16] + "..." if len(fp) > 16 else fp, None),
                ("Capital / Max Exp", str(snap.settings.get("max_exposure", "UNAVAILABLE")), None),
                ("Per-Trade Risk", str(snap.settings.get("per_trade_risk", "UNAVAILABLE")), None),
                ("Daily Loss Cap", str(snap.settings.get("daily_loss_ceiling", "UNAVAILABLE")), None),
                ("Max Trades / Day", str(snap.settings.get("max_trades_per_day", "UNAVAILABLE")), None),
                ("Max Open Pos", str(snap.settings.get("max_open_positions", "UNAVAILABLE")), None),
                ("Spread / Vol", f"{snap.settings.get('max_spread_pct', 'N/A')}% / {snap.settings.get('min_volume', 'N/A')}", None),
                ("Quote / Meta Age", f"{snap.settings.get('max_quote_age_seconds', 'N/A')}s / {snap.settings.get('max_metadata_age_days', 'N/A')}d", None),
                ("Cost / Slippage", f"{costs.get('transaction_costs', 'N/A')} / {costs.get('slippage', 'N/A')} per lot", None),
                ("Runtime Confirm", str(paper.risk_confirmed) if paper else "UNKNOWN", "OK" if (paper and paper.risk_confirmed) else "AMBER"),
            ]
        )

        # Load draft inputs when approved snapshot changes
        snap_key = (snap.config_path, tuple(sorted((k, str(v)) for k, v in snap.settings.items())))
        if snap_key != self._draft_loaded_key:
            self._draft_loaded_key = snap_key
            for field, edit in self._draft_inputs.items():
                val = snap.settings.get(field)
                edit.blockSignals(True)
                edit.setText("" if val is None else str(val))
                edit.blockSignals(False)

        modified, local_errs = self._refresh_draft_diff()
        self._rebuild_registry_rows()

        # Zone D: Risk Validation & Preflight
        schema_st = "REJECTED" if (snap.error or not snap.loaded) else "VALID"
        range_st = "REJECTED" if local_errs else ("VALID" if snap.loaded else "UNAVAILABLE")
        fp_match = bool(paper and paper.risk_confirmed and paper.risk_profile_id == prof_id)
        mkt_st = dash.feed_overall_state if dash else "UNAVAILABLE"
        sess_st = dash.market_session_status if dash else "UNAVAILABLE"
        self.val_matrix.set_entries(
            [
                ("Schema Validity", schema_st, "OK" if schema_st == "VALID" else "CRITICAL"),
                ("Range & Cross-Check", range_st, "OK" if range_st == "VALID" else "CRITICAL"),
                ("Owner Approval", "APPROVED" if snap.owner_approved else "REJECTED", "OK" if snap.owner_approved else "CRITICAL"),
                ("Fingerprint Match", "VALID" if fp_match else "PENDING (Confirm Risk)", "OK" if fp_match else "AMBER"),
                ("Runtime Confirm", "APPROVED" if (paper and paper.risk_confirmed) else "PENDING", "OK" if (paper and paper.risk_confirmed) else "AMBER"),
                ("Market Data", mkt_st, "AMBER"),
                ("Session Readiness", sess_st, "NEUTRAL"),
                ("Execution Gate", "PAPER ONLY (REAL_EXEC=False)", "CRITICAL"),
            ]
        )

        # Zone E: Runtime Risk Authority
        rt_prof = paper.risk_profile_id if paper else "UNAVAILABLE"
        rt_conf = str(paper.risk_confirmed) if paper else "UNAVAILABLE"
        rt_sess = paper.session_state if paper else "UNAVAILABLE"
        rt_auth = paper.risk_decision if paper else "UNAVAILABLE"
        pending_why = "Confirmed for active runtime" if (paper and paper.risk_confirmed) else "Operator must run Confirm Risk before Start PAPER"
        self.runtime_matrix.set_entries(
            [
                ("Runtime Profile", rt_prof, "OK" if (paper and paper.risk_confirmed) else "AMBER"),
                ("Runtime Confirmed", rt_conf, "OK" if (paper and paper.risk_confirmed) else "AMBER"),
                ("Session State", rt_sess, rt_sess if paper else None),
                ("Risk Authority", rt_auth, None),
                ("Pending Reason", pending_why, "AMBER" if not (paper and paper.risk_confirmed) else "OK"),
                ("Draft Diffs", f"{modified} modified field(s)", "AMBER" if modified else None),
            ]
        )

        # Zone F: Governance & Audit (preserving existing keys)
        self.gov_matrix.set_entries(
            [
                ("Config Source", snap.config_path or "config/operator/desk_config.json", None),
                ("Owner Approved", str(snap.owner_approved), "OK" if snap.owner_approved else "ERROR"),
                ("Environment", snap.environment, None),
                ("Silent Mutation", "DISABLED", "OK"),
                ("Profile ID", prof_id, None),
                ("Approved At", app_at, None),
                ("Fingerprint", fp[:20] + "..." if len(fp) > 20 else fp, None),
                ("Safety Invariants", "REAL_EXEC=False | MUT=False", "CRITICAL"),
            ]
        )


class MarketIntelligenceScreen(QWidget):
    """Screen 8: NIFTY Market Intelligence & Regime Analysis Centre (INDEX-ONLY DATA MODE)."""

    def __init__(
        self,
        read_bars_fn: Callable[..., CompletedBarsSnapshot] | None = None,
        on_refresh: Callable[[], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._read_bars_fn = read_bars_fn
        self._on_refresh = on_refresh or (lambda: None)
        self._on_navigate = on_navigate or (lambda _s: None)
        self._timeframe = "5m"
        self._last_snap: DashboardSnapshot | None = None
        self._last_intel: NiftyIntelligenceSnapshot | None = None
        self._last_decision: TradeDecisionSnapshot | None = None
        self._all_history_rows: list[tuple[str, str, str, str, str, str]] = []
        self._last_bars_snap: CompletedBarsSnapshot | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Market Intelligence",
                "NIFTY 50 index regime, price action, levels, sentiment & decision intelligence • INDEX-ONLY DATA MODE",
            )
        )

        # Strict Options Boundary Strip + Refresh + Navigation
        strip = QHBoxLayout()
        strip.setSpacing(6)
        self.badge_opt = StatusBadge("OPTIONS ACCESS: NOT ENABLED", "AMBER")
        self.badge_opt_fn = StatusBadge("OPTIONS FUNCTIONALITY: DEFERRED", "AMBER")
        self.badge_scope = StatusBadge("DATA SCOPE: NIFTY INDEX ONLY", "MOCK")
        self.badge_real = StatusBadge("REAL EXEC: DISABLED", "CRITICAL")
        for b in (self.badge_opt, self.badge_opt_fn, self.badge_scope, self.badge_real):
            strip.addWidget(b)
        strip.addStretch(1)
        self.btn_open_trade_ws = QPushButton("Trading Workspace ->")
        self.btn_open_trade_ws.setObjectName("GhostBtn")
        self.btn_open_trade_ws.clicked.connect(lambda: self._on_navigate("Trading Workspace"))
        self.btn_open_strategies = QPushButton("Strategies ->")
        self.btn_open_strategies.setObjectName("GhostBtn")
        self.btn_open_strategies.clicked.connect(lambda: self._on_navigate("Strategies"))
        self.btn_open_perf = QPushButton("Performance ->")
        self.btn_open_perf.setObjectName("GhostBtn")
        self.btn_open_perf.clicked.connect(lambda: self._on_navigate("Performance"))
        self.btn_refresh = QPushButton("↻ Refresh")
        self.btn_refresh.setObjectName("GhostBtn")
        self.btn_refresh.clicked.connect(self._handle_refresh)
        for w in (self.btn_open_trade_ws, self.btn_open_strategies, self.btn_open_perf, self.btn_refresh):
            strip.addWidget(w)
        root.addLayout(strip)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(6)

        # Zone A: NIFTY Market Overview
        self.overview_panel = QorvexPanel("ZONE A • NIFTY MARKET OVERVIEW", "INDEX_ONLY")
        self.overview_matrix = KeyValueMatrix(columns=3)
        self.overview_panel.body_layout.addWidget(self.overview_matrix)
        lay.addWidget(self.overview_panel)

        # Middle Split: Zone B (Candlestick Workspace) + Zone C (Regime & Momentum) + Zone D (Support/Resistance)
        mid_split = QSplitter(Qt.Orientation.Horizontal)
        mid_split.setHandleWidth(3)

        self.chart_panel = QorvexPanel("ZONE B • NIFTY INDEX CANDLESTICK WORKSPACE", "INDEX_OHLC")
        cbar = QHBoxLayout()
        cbar.setSpacing(5)
        self.btn_1m = QPushButton("1m")
        self.btn_1m.setObjectName("GhostBtn")
        self.btn_1m.clicked.connect(lambda: self._set_tf("1m"))
        self.btn_5m = QPushButton("5m")
        self.btn_5m.setObjectName("PrimaryGoldBtn")
        self.btn_5m.clicked.connect(lambda: self._set_tf("5m"))
        self.btn_fit_chart = QPushButton("Fit / Reset")
        self.btn_fit_chart.setObjectName("SecondaryBtn")
        self.btn_fit_chart.clicked.connect(self._fit_chart)
        self.lbl_chart_status = QLabel("TF: 5m | VOLUME: UNAVAILABLE (NIFTY INDEX)")
        self.lbl_chart_status.setObjectName("MutedText")
        cbar.addWidget(self.btn_1m)
        cbar.addWidget(self.btn_5m)
        cbar.addWidget(self.btn_fit_chart)
        cbar.addWidget(self.lbl_chart_status, 1)
        self.chart_panel.body_layout.addLayout(cbar)
        self.chart = FinancialCandlestickChart(
            "NO COMPLETED NIFTY INDEX CANDLES AVAILABLE",
            load_older_fn=self._handle_backfill,
        )
        self.chart.setMinimumHeight(210)
        self.chart_panel.body_layout.addWidget(self.chart, 1)
        mid_split.addWidget(self.chart_panel)

        right_col = QSplitter(Qt.Orientation.Vertical)
        right_col.setHandleWidth(3)

        self.mkt_panel = QorvexPanel("ZONE C • MARKET REGIME & MOMENTUM", "READ_ONLY_LOCAL")
        self.mkt_matrix = KeyValueMatrix(columns=1)
        self.mkt_panel.body_layout.addWidget(self.mkt_matrix)
        right_col.addWidget(self.mkt_panel)

        self.levels_panel = QorvexPanel("ZONE D • SUPPORT, RESISTANCE & MARKET LEVELS", "CALCULATED_VS_SESSION")
        self.levels_matrix = KeyValueMatrix(columns=1)
        self.levels_panel.body_layout.addWidget(self.levels_matrix)
        right_col.addWidget(self.levels_panel)

        mid_split.addWidget(right_col)
        mid_split.setSizes([760, 560])
        lay.addWidget(mid_split, 1)

        # Bottom Split: Zone E (Sentiment & Decision Intelligence) + Zone F (Data Quality & Validation)
        bot_split = QSplitter(Qt.Orientation.Horizontal)
        bot_split.setHandleWidth(3)

        self.strat_panel = QorvexPanel("ZONE E • SENTIMENT & DECISION INTELLIGENCE", DATA_SOURCE_UNAVAILABLE)
        self.strat_matrix = KeyValueMatrix(columns=2)
        self.strat_panel.body_layout.addWidget(self.strat_matrix)
        self.lbl_explanation = QLabel("Explanation: --")
        self.lbl_explanation.setObjectName("MutedText")
        self.lbl_explanation.setWordWrap(True)
        self.strat_panel.body_layout.addWidget(self.lbl_explanation)

        hflt = QHBoxLayout()
        hflt.setSpacing(6)
        self.hist_search = QLineEdit()
        self.hist_search.setPlaceholderText("Search decision history...")
        self.hist_search.textChanged.connect(self._apply_history_filter)
        self.hist_status_filter = QComboBox()
        self.hist_status_filter.addItems(["All Decisions", "QUALIFIED", "WAIT / HOLD", "REJECTED"])
        self.hist_status_filter.currentIndexChanged.connect(self._apply_history_filter)
        hflt.addWidget(self.hist_search, 1)
        hflt.addWidget(self.hist_status_filter)
        self.strat_panel.body_layout.addLayout(hflt)

        self.history_table = InstitutionalTable(
            ["Candle Time", "Bias", "Trend", "Vol%", "Strategy", "Candidate / Reason"]
        )
        self.history_table.setSortingEnabled(True)
        self.history_table.setMinimumHeight(130)
        self.strat_panel.body_layout.addWidget(self.history_table, 1)
        bot_split.addWidget(self.strat_panel)

        self.quality_panel = QorvexPanel("ZONE F • DATA QUALITY & INTELLIGENCE VALIDATION", "DIAGNOSTICS")
        self.quality_matrix = KeyValueMatrix(columns=1)
        self.quality_panel.body_layout.addWidget(self.quality_matrix)
        bot_split.addWidget(self.quality_panel)

        bot_split.setSizes([860, 460])
        lay.addWidget(bot_split)

        scroll.setWidget(body)
        root.addWidget(scroll, 1)

    def _handle_refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        try:
            self._on_refresh()
        finally:
            self.btn_refresh.setEnabled(True)

    def _fit_chart(self) -> None:
        self._refresh_chart(force_fit=True)

    def _set_tf(self, tf: str) -> None:
        self._timeframe = tf
        self.btn_1m.setObjectName("PrimaryGoldBtn" if tf == "1m" else "GhostBtn")
        self.btn_5m.setObjectName("PrimaryGoldBtn" if tf == "5m" else "GhostBtn")
        for b in (self.btn_1m, self.btn_5m):
            b.style().unpolish(b)
            b.style().polish(b)
        self._refresh_chart(force_fit=True)

    def _handle_backfill(self, earliest_ts: str):
        if self._read_bars_fn is None:
            return ()
        try:
            bars_snap = self._read_bars_fn(self._timeframe, end_at=earliest_ts)
        except TypeError:
            return ()
        if bars_snap and bars_snap.bars:
            return bars_snap.bars
        return ()

    def _refresh_chart(self, *, force_fit: bool = False) -> CompletedBarsSnapshot | None:
        if self._read_bars_fn is None:
            self.chart.set_bars([], label=f"NIFTY {self._timeframe}", force_fit=True)
            self.chart_panel.set_source(DATA_SOURCE_UNAVAILABLE)
            self.lbl_chart_status.setText(f"TF: {self._timeframe} | Bars: UNAVAILABLE | VOLUME: UNAVAILABLE")
            return None
        bars_snap = self._read_bars_fn(self._timeframe)
        self._last_bars_snap = bars_snap
        self.chart.set_bars(bars_snap.bars, label=f"NIFTY {bars_snap.timeframe}", force_fit=force_fit)
        age_txt = f"{bars_snap.age_seconds:.0f}s" if bars_snap.age_seconds is not None else "N/A"
        vol_txt = "VOLUME: UNAVAILABLE (NIFTY INDEX)"
        self.lbl_chart_status.setText(
            f"TF: {bars_snap.timeframe} | Bars: {len(bars_snap.bars)} | {bars_snap.freshness} ({age_txt}) | {vol_txt}"
        )
        self.chart_panel.set_source("LIVE_ENGINE" if bars_snap.freshness == "FRESH" else "DEGRADED")
        return bars_snap

    @staticmethod
    def _compute_session_metrics(bars_snap: CompletedBarsSnapshot | None, spot_str: str) -> dict[str, str]:
        out = {
            "chg_pts": "UNAVAILABLE",
            "chg_pct": "UNAVAILABLE",
            "cur_hi": "UNAVAILABLE",
            "cur_lo": "UNAVAILABLE",
            "prev_hi": "UNAVAILABLE",
            "prev_lo": "UNAVAILABLE",
        }
        if bars_snap is None or not bars_snap.bars:
            return out
        by_date: dict[str, list] = {}
        for b in bars_snap.bars:
            ts = str(getattr(b, "timestamp", "") or "")
            if len(ts) >= 10:
                by_date.setdefault(ts[:10], []).append(b)
        if not by_date:
            return out
        dates = sorted(by_date.keys())
        cur_bars = by_date[dates[-1]]
        out["cur_hi"] = f"{max(float(b.high) for b in cur_bars):.2f}"
        out["cur_lo"] = f"{min(float(b.low) for b in cur_bars):.2f}"
        # Genuine session open requires 09:15 IST bar on current session date
        open_bar = next((b for b in cur_bars if "T09:15" in str(getattr(b, "timestamp", ""))), None)
        if open_bar is not None:
            try:
                ref_open = float(open_bar.open)
                cur_close = float(spot_str) if spot_str not in ("", "UNAVAILABLE", "NOT AVAILABLE", "--") else float(cur_bars[-1].close)
                if ref_open > 0:
                    diff = cur_close - ref_open
                    out["chg_pts"] = f"{diff:+.2f}"
                    out["chg_pct"] = f"{(diff / ref_open) * 100:+.2f}%"
            except (TypeError, ValueError):
                pass
        if len(dates) >= 2:
            prev_bars = by_date[dates[-2]]
            out["prev_hi"] = f"{max(float(b.high) for b in prev_bars):.2f}"
            out["prev_lo"] = f"{min(float(b.low) for b in prev_bars):.2f}"
        return out

    def _apply_history_filter(self) -> None:
        q = self.hist_search.text().strip().lower()
        st_f = self.hist_status_filter.currentText()
        filtered = []
        for r in self._all_history_rows:
            row_st = (r[3] or "").upper()
            if st_f == "QUALIFIED" and "QUALIFIED" not in row_st:
                continue
            if st_f == "WAIT / HOLD" and "WAIT" not in row_st and "HOLD" not in row_st:
                continue
            if st_f == "REJECTED" and "REJECTED" not in row_st:
                continue
            if q and not any(q in str(c).lower() for c in r):
                continue
            filtered.append(r)
        was_sort = self.history_table.isSortingEnabled()
        self.history_table.setSortingEnabled(False)
        self.history_table.set_rows(filtered)
        self.history_table.setSortingEnabled(was_sort)

    def render(
        self,
        snap: DashboardSnapshot,
        intel: NiftyIntelligenceSnapshot | None = None,
        decision: TradeDecisionSnapshot | None = None,
    ) -> None:
        self._last_snap = snap
        self._last_intel = intel
        self._last_decision = decision

        bars_snap = self._refresh_chart(force_fit=False)
        spot_val = (intel.last_close if intel and intel.last_close else None) or snap.nifty_spot or "UNAVAILABLE"
        sess_m = self._compute_session_metrics(bars_snap, str(spot_val))

        # Distinguish LIVE vs DELAYED vs HISTORICAL vs STALE vs UNAVAILABLE
        mkt_sess = snap.market_session_status or "UNKNOWN"
        f5m = intel.freshness_5m if intel else snap.candle_freshness_status
        conn_up = (snap.market_data_connection or "").upper()
        is_conn = ("CONNECTED" in conn_up) and ("DISCONNECTED" not in conn_up)
        if "CLOSED" in mkt_sess.upper():
            fresh_cls = "HISTORICAL"
        elif f5m == "FRESH" and is_conn:
            fresh_cls = "LIVE"
        elif f5m == "STALE":
            fresh_cls = "STALE"
        elif spot_val in ("UNAVAILABLE", "NOT AVAILABLE"):
            fresh_cls = "UNAVAILABLE"
        else:
            fresh_cls = "DELAYED"

        # Zone A: NIFTY Market Overview
        self.overview_panel.set_source(intel.source if intel else snap.market_data_source)
        self.overview_matrix.set_entries(
            [
                ("NIFTY 50 Value", str(spot_val), None),
                ("Session Chg (pts)", sess_m["chg_pts"], None),
                ("Session Chg (%)", sess_m["chg_pct"], None),
                ("Market Session", mkt_sess, "OPEN" if "OPEN" in mkt_sess.upper() else "NEUTRAL"),
                ("Market Bias", f"{intel.bias} ({intel.strength})" if intel else "UNAVAILABLE", "OK" if (intel and intel.bias == "BULLISH") else None),
                ("Data Source", intel.source if intel else snap.market_data_source, None),
                ("Last Candle TS", (intel.last_5m_at if intel else None) or snap.latest_5m_timestamp or "NONE", None),
                ("Feed Connection", f"{snap.market_data_connection} ({_feed_status_text(snap)})", _feed_kind(snap)),
                ("Data Freshness", fresh_cls, "OK" if fresh_cls == "LIVE" else ("AMBER" if fresh_cls in ("HISTORICAL", "DELAYED") else "CRITICAL")),
            ]
        )

        if intel is None:
            self.mkt_panel.set_source(snap.market_data_source)
            self.mkt_matrix.set_entries(
                [
                    ("NIFTY 50 Spot", snap.nifty_spot, None),
                    ("Session Status", snap.market_session_status, None),
                    ("Latest 1m Bar", snap.latest_1m_timestamp, None),
                    ("Latest 5m Bar", snap.latest_5m_timestamp, None),
                    ("Candle Health", snap.candle_freshness_status, None),
                    ("Feed State", _feed_status_text(snap), _feed_kind(snap)),
                    ("Data Quality", snap.data_quality_detail, _quality_kind(snap)),
                ]
            )
            self.levels_matrix.set_entries(
                [
                    ("Support / Resist", "UNAVAILABLE", "AMBER"),
                    ("Cur Sess H / L", f"{sess_m['cur_hi']} / {sess_m['cur_lo']}", None),
                    ("Prev Sess H / L", f"{sess_m['prev_hi']} / {sess_m['prev_lo']}", None),
                    ("VWAP", "UNAVAILABLE (index has no vol)", "AMBER"),
                ]
            )
            self.strat_panel.set_source(DATA_SOURCE_UNAVAILABLE)
            self.strat_matrix.set_entries([("Status", "Analysis snapshot unavailable", "UNAVAILABLE")])
            self.lbl_explanation.setText("Explanation: Analysis snapshot unavailable.")
            self._all_history_rows = []
            self._apply_history_filter()
            self.quality_matrix.set_entries(
                [
                    ("NIFTY Index Data", "UNAVAILABLE", "AMBER"),
                    ("1m / 5m Freshness", snap.candle_freshness_status, None),
                    ("Tick Age", snap.tick_age_display, None),
                    ("Validation", "Analysis snapshot unavailable", "AMBER"),
                ]
            )
            return

        bias_kind = "OK" if intel.bias == "BULLISH" else ("ERROR" if intel.bias == "BEARISH" else None)
        self.mkt_panel.set_source("LIVE_ENGINE" if intel.available and intel.freshness_5m == "FRESH" else "DEGRADED")
        cur_regime = getattr(intel, "regime_display", None) or (decision.current.regime if decision and decision.current else None) or intel.trend
        assessed_ts = intel.assessed_at.isoformat() if hasattr(intel.assessed_at, "isoformat") else str(intel.assessed_at)
        self.mkt_matrix.set_entries(
            [
                ("Market Regime", f"{cur_regime} ({getattr(intel, 'regime', 'UNAVAILABLE')})", None),
                ("Session State", str(getattr(intel, "session_state", "UNKNOWN")), "WARN"),
                ("Trend Direction", intel.trend, None),
                ("Market Bias", f"{intel.bias} (strength {intel.strength})", bias_kind),
                ("Momentum", f"{intel.momentum} ({intel.momentum_pct}%)", None),
                ("Volatility %", f"{intel.volatility_pct}%", None),
                ("Structure", intel.strategy_assessment, None),
                ("NON_EXECUTABLE", "True — analytical only, never a broker order", "CRITICAL"),
                ("No-Trade Reason", str(getattr(intel, "no_trade_reason", "") or intel.rejection_reason), "WARN"),
                ("Source / Updated", f"{intel.source} @ {assessed_ts}", None),
            ]
        )

        # Zone D: Support, Resistance & Market Levels
        self.levels_matrix.set_entries(
            [
                ("Calc Support", str(intel.support or "UNAVAILABLE"), None),
                ("Calc Resistance", str(intel.resistance or "UNAVAILABLE"), None),
                ("Cur Sess High / Low", f"{sess_m['cur_hi']} / {sess_m['cur_lo']}", None),
                ("Prev Sess High / Low", f"{sess_m['prev_hi']} / {sess_m['prev_lo']}", None),
                ("VWAP (Calculated)", str(intel.vwap or "UNAVAILABLE (no index vol)"), "AMBER" if "UNAVAILABLE" in str(intel.vwap) else None),
            ]
        )

        # Zone E: Sentiment & Decision Intelligence
        self.strat_panel.set_source("LIVE_ENGINE" if intel.available else DATA_SOURCE_UNAVAILABLE)
        news_sent = "UNAVAILABLE (No external news feed)"
        if decision is not None:
            cur = decision.current
            dec_kind = (
                "OK"
                if cur.final_decision == "QUALIFIED"
                else ("WARN" if cur.final_decision == "WAIT" else "ERROR")
            )
            risk_kind = "OK" if cur.risk_status == "APPROVED" else "ERROR"
            self.strat_matrix.set_entries(
                [
                    ("Current Setup", cur.setup_classification, None),
                    ("Current Decision", f"{cur.final_decision} ({cur.confirmation_status})", dec_kind),
                    _qualification_entry(decision),
                    _historical_evidence_entry(decision),
                    _provisional_plan_entry(decision),
                    ("Risk Budget Check", f"{_risk_budget_label(cur.risk_status)} — {cur.risk_summary}", risk_kind),
                    ("Last Hist. Qualified", _latest_historical_qualified(decision), None),
                    ("Tech Sentiment", str(getattr(intel, "market_derived_sentiment", None) or intel.sentiment), None),
                    ("News Sentiment", news_sent, "AMBER"),
                    ("Sentiment Source", str(getattr(intel, "sentiment_source", "UNAVAILABLE")), "AMBER"),
                    ("Options Ready", "NO (OPTIONS ACCESS: NOT ENABLED)", "WARN"),
                    ("NON_EXECUTABLE", "True", "CRITICAL"),
                ]
            )
            err_suffix = f" | Error: {intel.error}" if intel.error else ""
            self.lbl_explanation.setText(
                f"Explanation: {cur.explanation}{err_suffix} | Note: Index-qualified signal != executable options trade."
            )
            self._all_history_rows = [
                (
                    h.candle_timestamp_5m,
                    h.market_bias,
                    h.setup_classification,
                    h.final_decision,
                    _risk_budget_label(h.risk_status),
                    h.explanation,
                )
                for h in decision.history
            ]
        else:
            self.strat_matrix.set_entries(
                [
                    ("Strategy Assessment", intel.strategy_assessment, None),
                    ("Candidate Status", intel.candidate_status, "WARN" if intel.candidate_status == "NO_SUITABLE_CANDIDATE" else "ERROR"),
                    ("Tech Sentiment", str(intel.sentiment), None),
                    ("News Sentiment", news_sent, "AMBER"),
                    ("Options Ready", "NO (OPTIONS ACCESS: NOT ENABLED)", "WARN"),
                ]
            )
            err_suffix = f" | Error: {intel.error}" if intel.error else ""
            self.lbl_explanation.setText(f"Explanation: {intel.rejection_reason}{err_suffix}")
            self._all_history_rows = [
                (
                    h.candle_timestamp,
                    h.bias,
                    h.trend,
                    h.volatility_pct,
                    h.strategy_assessment,
                    f"{h.candidate_status}: {h.rejection_reason}",
                )
                for h in intel.history
            ]
        self._apply_history_filter()

        # Zone F: Data Quality & Intelligence Validation
        missing_ind = []
        if "UNAVAILABLE" in str(intel.vwap).upper():
            missing_ind.append("VWAP")
        missing_ind.extend(["News Sentiment", "NFO Options"])
        fails = ", ".join(decision.current.failed_conditions) if (decision and decision.current.failed_conditions) else (", ".join(intel.warnings) if intel.warnings else "NONE")
        self.quality_matrix.set_entries(
            [
                ("NIFTY Index Data", "AVAILABLE" if intel.available else "UNAVAILABLE", "OK" if intel.available else "AMBER"),
                ("1m / 5m Freshness", f"1m={intel.freshness_1m} | 5m={intel.freshness_5m}", "OK" if (intel.freshness_1m == "FRESH" and intel.freshness_5m == "FRESH") else "AMBER"),
                ("Last Completed", f"1m={intel.last_1m_at} | 5m={intel.last_5m_at}", None),
                ("Tick Age", snap.tick_age_display, None),
                ("Missing Indicators", ", ".join(missing_ind), "AMBER"),
                ("Calculation Status", intel.quality, None),
                ("Intel Updated", assessed_ts, None),
                ("Validation Fails", fails, "AMBER" if fails != "NONE" else "OK"),
            ]
        )


class _ServiceTopologyWidget(QWidget):
    """Interactive directional dependency map of verified QORVEX components."""

    _EDGES: tuple[tuple[str, str], ...] = (
        ("QORVEX Desktop", "Engine API"),
        ("Engine API", "Paper Engine"),
        ("Paper Engine", "PostgreSQL"),
        ("Collector", "PostgreSQL"),
        ("Supervisor", "Collector"),
        ("Paper Engine", "Decision Engine"),
        ("Journal", "SQLite"),
    )

    _POSITIONS: dict[str, tuple[float, float]] = {
        "QORVEX Desktop": (0.14, 0.22),
        "Engine API": (0.46, 0.22),
        "Paper Engine": (0.78, 0.22),
        "Supervisor": (0.14, 0.62),
        "Collector": (0.46, 0.62),
        "PostgreSQL": (0.78, 0.62),
        "Decision Engine": (0.78, 0.88),
        "Journal": (0.14, 0.88),
        "SQLite": (0.46, 0.88),
    }

    def __init__(self, on_select_node: Callable[[str], None], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on_select = on_select_node
        self._nodes: dict[str, dict[str, str]] = {}
        self._selected: str = "Paper Engine"
        self.setMinimumHeight(235)
        self.setMouseTracking(True)

    def set_topology(self, nodes: dict[str, dict[str, str]], selected: str) -> None:
        self._nodes = nodes
        self._selected = selected
        self.update()

    def _node_rect(self, name: str) -> tuple[int, int, int, int]:
        rx, ry = self._POSITIONS.get(name, (0.5, 0.5))
        w = max(116, min(145, int(self.width() * 0.26)))
        h = 42
        cx = int(self.width() * rx)
        cy = int(self.height() * ry)
        return cx - w // 2, cy - h // 2, w, h

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        pt = event.position() if hasattr(event, "position") else event.pos()
        px, py = int(pt.x()), int(pt.y())
        for name in self._POSITIONS:
            x, y, w, h = self._node_rect(name)
            if x <= px <= x + w and y <= py <= y + h:
                self._selected = name
                self._on_select(name)
                self.update()
                return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        from PySide6.QtGui import QColor, QFont, QPainter, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen_edge = QPen(QColor(QORVEX_COLORS["border"]))
        pen_edge.setWidth(2)
        painter.setPen(pen_edge)
        for src, dst in self._EDGES:
            sx, sy, sw, sh = self._node_rect(src)
            dx, dy, dw, dh = self._node_rect(dst)
            x1, y1 = sx + sw // 2, sy + sh // 2
            x2, y2 = dx + dw // 2, dy + dh // 2
            painter.drawLine(x1, y1, x2, y2)
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2
            painter.setBrush(QColor(QORVEX_COLORS["gold"]))
            painter.drawEllipse(mx - 3, my - 3, 6, 6)

        font_title = QFont("Manrope", 8, QFont.Weight.Bold)
        font_sub = QFont("IBM Plex Mono", 7)
        for name in self._POSITIONS:
            x, y, w, h = self._node_rect(name)
            info = self._nodes.get(name, {})
            st = info.get("state", "UNKNOWN")
            _, bdr, fg = badge_palette(st)
            is_sel = name == self._selected
            painter.setPen(QPen(QColor(QORVEX_COLORS["gold"] if is_sel else bdr), 2 if is_sel else 1))
            painter.setBrush(QColor(QORVEX_COLORS["bg_surface_alt"] if is_sel else QORVEX_COLORS["bg_navy"]))
            painter.drawRoundedRect(x, y, w, h, 4, 4)

            painter.setPen(QColor(QORVEX_COLORS["silver"]))
            painter.setFont(font_title)
            pid_txt = f" ({info['pid']})" if info.get("pid") and info["pid"] != "N/A" else ""
            painter.drawText(x + 6, y + 4, w - 12, 16, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, f"{name}{pid_txt}")

            painter.setPen(QColor(fg))
            painter.setFont(font_sub)
            painter.drawText(x + 6, y + 21, w - 12, 16, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, st)


class SystemMonitoringScreen(QWidget):
    """Screen 9: System & Monitoring | Institutional Operations Command Centre (Strictly Observational)."""

    _RIBBON_SERVICES: tuple[str, ...] = (
        "QORVEX Desktop",
        "Paper Engine",
        "Engine API",
        "PostgreSQL",
        "Collector",
        "Supervisor",
        "Journal",
        "Decision Engine",
    )

    def __init__(
        self,
        on_refresh: Callable[[], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        read_bars_fn: Callable[[str], CompletedBarsSnapshot] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_refresh = on_refresh or (lambda: None)
        self._on_navigate = on_navigate or (lambda _s: None)
        self._read_bars_fn = read_bars_fn
        self._events: tuple[SystemEventItem, ...] = ()
        self._refreshed_at: datetime | None = None
        self._last_snap: DashboardSnapshot | None = None
        self._last_paper: PaperWorkspaceSnapshot | None = None
        self._last_risk: RiskConfigSnapshot | None = None
        self._last_live_intel: dict | None = None
        self._last_journal: TradeJournalSnapshot | None = None
        self._last_decision: TradeDecisionSnapshot | None = None
        self._nodes: dict[str, dict[str, str]] = {}
        self._selected_service: str = "Paper Engine"
        self._displayed_rows: list[dict[str, str]] = []
        self._ribbon_buttons: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Operations Command Centre",
                "Strictly observational infrastructure topology, burst-aware event stream & safety diagnostics",
            )
        )

        # TOP: Service Health Ribbon + Controls
        rib_bar = QHBoxLayout()
        rib_bar.setSpacing(4)
        for svc in self._RIBBON_SERVICES:
            b = QPushButton(f"{svc}\nUNKNOWN")
            b.setObjectName("GhostBtn")
            b.setMinimumHeight(34)
            b.clicked.connect(lambda _c=False, s=svc: self._select_service(s))
            rib_bar.addWidget(b, 1)
            self._ribbon_buttons[svc] = b

        ctrl_col = QVBoxLayout()
        ctrl_col.setSpacing(2)
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        self.btn_refresh_all = QPushButton("↻ Refresh All")
        self.btn_refresh_all.setObjectName("PrimaryGoldBtn")
        self.btn_refresh_all.clicked.connect(self._handle_refresh_all)
        self.btn_refresh_selected = QPushButton("Refresh Selected")
        self.btn_refresh_selected.setObjectName("SecondaryBtn")
        self.btn_refresh_selected.clicked.connect(self._handle_refresh_selected)
        btn_row.addWidget(self.btn_refresh_all)
        btn_row.addWidget(self.btn_refresh_selected)
        ctrl_col.addLayout(btn_row)
        self.lbl_ops_feedback = QLabel("Observational mode active (process controls disabled)")
        self.lbl_ops_feedback.setObjectName("MutedText")
        ctrl_col.addWidget(self.lbl_ops_feedback)
        rib_bar.addLayout(ctrl_col)
        root.addLayout(rib_bar)

        # MAIN ASYMMETRIC SPLIT: Left Topology + Right Event Stream
        main_split = QSplitter(Qt.Orientation.Horizontal)
        main_split.setHandleWidth(3)

        left_panel = QorvexPanel("SERVICE DEPENDENCY TOPOLOGY", "READ_ONLY_LOCAL")
        self.topology_widget = _ServiceTopologyWidget(self._select_service)
        left_panel.body_layout.addWidget(self.topology_widget, 1)
        self.lbl_node_detail = QLabel("Select a service node above to inspect verified status, PID, and diagnostics.")
        self.lbl_node_detail.setObjectName("MonoValue")
        self.lbl_node_detail.setWordWrap(True)
        left_panel.body_layout.addWidget(self.lbl_node_detail)
        nav_row = QHBoxLayout()
        nav_row.setSpacing(4)
        self.btn_nav_dash = QPushButton("Dashboard ->")
        self.btn_nav_dash.setObjectName("GhostBtn")
        self.btn_nav_dash.clicked.connect(lambda: self._on_navigate("Dashboard"))
        self.btn_nav_risk = QPushButton("Risk & Config ->")
        self.btn_nav_risk.setObjectName("GhostBtn")
        self.btn_nav_risk.clicked.connect(lambda: self._on_navigate("Risk & Configuration"))
        self.btn_nav_intel = QPushButton("Market Intel ->")
        self.btn_nav_intel.setObjectName("GhostBtn")
        self.btn_nav_intel.clicked.connect(lambda: self._on_navigate("Market Intelligence"))
        for b in (self.btn_nav_dash, self.btn_nav_risk, self.btn_nav_intel):
            nav_row.addWidget(b)
        nav_row.addStretch(1)
        left_panel.body_layout.addLayout(nav_row)
        main_split.addWidget(left_panel)

        self.ev_panel = QorvexPanel("OPERATIONAL EVENT STREAM (BURST-GROUPED & REDACTED)", "READ_ONLY_LOCAL")
        flt = QHBoxLayout()
        flt.setSpacing(4)
        self.sev_combo = QComboBox()
        self.sev_combo.addItems(["ALL", "CRITICAL", "WARNING", "INFO"])
        self.sev_combo.currentTextChanged.connect(self._apply_event_filters)
        self.src_combo = QComboBox()
        self.src_combo.addItem("ALL")
        self.src_combo.currentTextChanged.connect(self._apply_event_filters)
        self.time_combo = QComboBox()
        self.time_combo.addItems(["ALL", "Last 15m", "Last 1h", "Last 24h"])
        self.time_combo.currentTextChanged.connect(self._apply_event_filters)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search message, type, source...")
        self.search_edit.textChanged.connect(self._apply_event_filters)
        self.chk_group_bursts = QCheckBox("Group Bursts")
        self.chk_group_bursts.setChecked(True)
        self.chk_group_bursts.stateChanged.connect(self._apply_event_filters)
        self.btn_reset_filters = QPushButton("All Events")
        self.btn_reset_filters.setObjectName("GhostBtn")
        self.btn_reset_filters.clicked.connect(self.reset_filters)
        self.lbl_ev_status = QLabel("Events: 0")
        self.lbl_ev_status.setObjectName("MonoValue")
        flt.addWidget(self.sev_combo)
        flt.addWidget(self.src_combo)
        flt.addWidget(self.time_combo)
        flt.addWidget(self.search_edit, 1)
        flt.addWidget(self.chk_group_bursts)
        flt.addWidget(self.btn_reset_filters)
        flt.addWidget(self.lbl_ev_status)
        self.ev_panel.body_layout.addLayout(flt)

        self.ev_table = InstitutionalTable(("Timestamp", "Severity", "Source", "Event Message", "Count"))
        self.ev_table.itemSelectionChanged.connect(self._on_event_selected)
        self.ev_panel.body_layout.addWidget(self.ev_table, 1)
        self.lbl_event_detail = QLabel("Select an event row to inspect burst history, first/last seen, and guidance.")
        self.lbl_event_detail.setObjectName("MutedText")
        self.lbl_event_detail.setWordWrap(True)
        self.ev_panel.body_layout.addWidget(self.lbl_event_detail)
        main_split.addWidget(self.ev_panel)
        main_split.setSizes([590, 740])
        root.addWidget(main_split, 1)

        # BOTTOM: Compact 5-Tab Diagnostic Workbench
        self.diag_tabs = QTabWidget()
        self.diag_tabs.setMaximumHeight(280)
        self.tab_infra_matrix = KeyValueMatrix(columns=3)
        self.tab_engine_matrix = KeyValueMatrix(columns=2)
        self.tab_mkt_matrix = KeyValueMatrix(columns=3)
        self.tab_safety_matrix = KeyValueMatrix(columns=2)
        self.tab_diag_matrix = KeyValueMatrix(columns=3)
        self._telemetry_scrolls: dict[str, QScrollArea] = {}
        for title, mat, scroll in (
            ("Infrastructure", self.tab_infra_matrix, True),
            ("Engine", self.tab_engine_matrix, False),
            ("Market Data", self.tab_mkt_matrix, True),
            ("Safety", self.tab_safety_matrix, True),
            ("Diagnostics", self.tab_diag_matrix, True),
        ):
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(6, 4, 6, 4)
            if scroll:
                area = QScrollArea()
                area.setWidgetResizable(True)
                area.setFrameShape(QFrame.Shape.NoFrame)
                area.setStyleSheet(
                    f"QScrollArea {{ background: {QORVEX_COLORS['bg_surface']}; border: none; }}"
                    f"QScrollArea > QWidget > QWidget {{ background: {QORVEX_COLORS['bg_surface']}; }}"
                )
                w.setStyleSheet(f"background: {QORVEX_COLORS['bg_surface']};")
                mat.setStyleSheet(f"background: {QORVEX_COLORS['bg_surface']};")
                area.setWidget(mat)
                wl.addWidget(area)
                self._telemetry_scrolls[title] = area
            else:
                wl.addWidget(mat)
            self.diag_tabs.addTab(w, title)
        root.addWidget(self.diag_tabs)

    @staticmethod
    def _redact_msg(text: str) -> str:
        from src.integrations.kite.redact import redact_text
        import re

        cleaned = redact_text(text)
        cleaned = re.sub(r"(?i)(token|password|secret|api_key|authorization)\s*[:=]\s*([^\s,;]+)", r"\1=[REDACTED]", cleaned)
        return cleaned

    def _handle_refresh_all(self) -> None:
        self.btn_refresh_all.setEnabled(False)
        self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_ops_feedback.setText("Refreshing all operational telemetry...")
        try:
            self._on_refresh()
            self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
            self.lbl_ops_feedback.setText("All telemetry refreshed (observational).")
        except Exception as exc:  # noqa: BLE001
            self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_ops_feedback.setText(f"Refresh error: {self._redact_msg(str(exc))}")
        finally:
            self.btn_refresh_all.setEnabled(True)

    def _handle_refresh_selected(self) -> None:
        self.btn_refresh_selected.setEnabled(False)
        self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_ops_feedback.setText(f"Refreshing {self._selected_service} diagnostics...")
        try:
            self._on_refresh()
            self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
            self.lbl_ops_feedback.setText(f"Verified {self._selected_service} state.")
        except Exception as exc:  # noqa: BLE001
            self.lbl_ops_feedback.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_ops_feedback.setText(f"Refresh error: {self._redact_msg(str(exc))}")
        finally:
            self.btn_refresh_selected.setEnabled(True)

    def _select_service(self, name: str) -> None:
        self._selected_service = name
        self.topology_widget.set_topology(self._nodes, self._selected_service)
        info = self._nodes.get(name, {})
        self.lbl_node_detail.setText(
            f"Node: {name} | State: {info.get('state', 'UNKNOWN')} | PID: {info.get('pid', 'N/A')} | "
            f"Conn: {info.get('conn', 'N/A')} | Checked: {info.get('checked_at', 'N/A')} — {info.get('reason', '')}"
        )

    def reset_filters(self) -> None:
        for cb in (self.sev_combo, self.src_combo, self.time_combo):
            cb.blockSignals(True)
            cb.setCurrentIndex(0)
            cb.blockSignals(False)
        self.search_edit.blockSignals(True)
        self.search_edit.clear()
        self.search_edit.blockSignals(False)
        self._apply_event_filters()

    def _apply_event_filters(self) -> None:
        sev = self.sev_combo.currentText().upper()
        src = self.src_combo.currentText()
        win = self.time_combo.currentText()
        q = self.search_edit.text().strip().lower()

        cutoff: datetime | None = None
        if win != "ALL" and self._refreshed_at is not None:
            delta_map = {
                "Last 15m": timedelta(minutes=15),
                "Last 1h": timedelta(hours=1),
                "Last 24h": timedelta(hours=24),
            }
            delta = delta_map.get(win)
            if delta is not None:
                cutoff = self._refreshed_at - delta

        matched: list[SystemEventItem] = []
        unparseable_excluded = 0
        for e in self._events:
            if sev != "ALL" and e.severity.upper() != sev:
                continue
            if src != "ALL" and e.source != src:
                continue
            if cutoff is not None:
                try:
                    ev_dt = datetime.fromisoformat(e.timestamp)
                except ValueError:
                    unparseable_excluded += 1
                    continue
                if ev_dt.tzinfo is None and cutoff.tzinfo is not None:
                    ev_dt = ev_dt.replace(tzinfo=cutoff.tzinfo)
                if ev_dt < cutoff:
                    continue
            red_msg = self._redact_msg(e.message)
            if q:
                hay = f"{e.timestamp} {e.severity} {e.source} {e.event_type} {red_msg}".lower()
                if q not in hay:
                    continue
            matched.append(e)

        rows: list[tuple[str, str, str, str, str]] = []
        meta_rows: list[dict[str, str]] = []
        if self.chk_group_bursts.isChecked():
            grouped: dict[tuple[str, str, str, str], dict[str, str | int]] = {}
            order: list[tuple[str, str, str, str]] = []
            for e in matched:
                red_msg = self._redact_msg(e.message)
                key = (e.severity.upper(), e.source, e.event_type, red_msg)
                if key not in grouped:
                    grouped[key] = {
                        "first": e.timestamp,
                        "last": e.timestamp,
                        "sev": e.severity,
                        "src": e.source,
                        "etype": e.event_type,
                        "msg": red_msg,
                        "count": 1,
                    }
                    order.append(key)
                else:
                    g = grouped[key]
                    g["count"] = int(g["count"]) + 1
                    g["first"] = min(str(g["first"]), e.timestamp)
                    g["last"] = max(str(g["last"]), e.timestamp)
            for key in order:
                g = grouped[key]
                cnt = int(g["count"])
                rows.append((str(g["last"]), str(g["sev"]), str(g["src"]), str(g["msg"]), f"x{cnt}" if cnt > 1 else "1"))
                meta_rows.append(
                    {
                        "first": str(g["first"]),
                        "last": str(g["last"]),
                        "sev": str(g["sev"]),
                        "src": str(g["src"]),
                        "etype": str(g["etype"]),
                        "msg": str(g["msg"]),
                        "count": str(cnt),
                    }
                )
        else:
            for e in matched:
                red_msg = self._redact_msg(e.message)
                rows.append((e.timestamp, e.severity, e.source, red_msg, "1"))
                meta_rows.append(
                    {
                        "first": e.timestamp,
                        "last": e.timestamp,
                        "sev": e.severity,
                        "src": e.source,
                        "etype": e.event_type,
                        "msg": red_msg,
                        "count": "1",
                    }
                )

        self._displayed_rows = meta_rows
        self.ev_table.set_rows(rows)
        suffix = f" ({unparseable_excluded} invalid-timestamp excluded)" if unparseable_excluded else ""
        if not self._events:
            self.lbl_ev_status.setText("No operational events recorded.")
        elif not matched:
            self.lbl_ev_status.setText(f"No matching events (0 / {len(self._events)}){suffix}")
        else:
            self.lbl_ev_status.setText(f"Showing {len(matched)} raw ({len(rows)} rows){suffix}")

    def _on_event_selected(self) -> None:
        r = self.ev_table.currentRow()
        if r < 0 or r >= len(self._displayed_rows):
            return
        m = self._displayed_rows[r]
        note = ""
        if "SESSION_EXPIRED" in m["etype"].upper() or "Kite session expired" in m["msg"]:
            note = " | Guidance: Persistent Kite auth expiration logged repeatedly by monitoring loop; manual owner renewal required (auto-renewal disabled)."
        self.lbl_event_detail.setText(
            f"[{m['sev']}] {m['src']} ({m['etype']}) • Count: {m['count']} • First: {m['first']} • Last: {m['last']} • {m['msg']}{note}"
        )

    def focus_event(self, *, timestamp: str = "", source: str = "", message: str = "") -> None:
        self.reset_filters()
        if self.chk_group_bursts.isChecked():
            self.chk_group_bursts.setChecked(False)
        for row in range(self.ev_table.rowCount()):
            ts_item = self.ev_table.item(row, 0)
            src_item = self.ev_table.item(row, 2)
            msg_item = self.ev_table.item(row, 3)
            if (
                (not timestamp or (ts_item and ts_item.text() == timestamp))
                and (not source or (src_item and src_item.text() == source))
                and (not message or (msg_item and msg_item.text() == message))
            ):
                self.ev_table.selectRow(row)
                break

    def render(
        self,
        snap: DashboardSnapshot,
        *,
        paper: PaperWorkspaceSnapshot | None = None,
        risk: RiskConfigSnapshot | None = None,
        journal: TradeJournalSnapshot | None = None,
        decision: TradeDecisionSnapshot | None = None,
    ) -> None:
        import os
        import re

        self._last_snap = snap
        self._last_paper = paper
        self._last_risk = risk
        self._last_journal = journal
        self._last_decision = decision
        self._events = snap.recent_events
        self._refreshed_at = snap.refreshed_at
        self.ev_panel.set_source(snap.feed_overall_state)

        ref_ts = snap.refreshed_at.strftime("%H:%M:%S") if hasattr(snap.refreshed_at, "strftime") else str(snap.refreshed_at)
        pid_m = re.search(r"PID\s*(\d+)", snap.trading_engine_status or "")
        eng_pid = pid_m.group(1) if pid_m else "N/A"
        eng_conn = "DISCONNECTED" if "DISCONNECTED" in (snap.trading_engine_status or "") else ("RUNNING" if "REMOTE" in (snap.trading_engine_status or "") else "HEALTHY")
        mkt_closed = "CLOSED" in (snap.market_session_status or "").upper()
        col_st = snap.collector_process_state or "UNKNOWN"
        col_reason = "Market closed (expected)" if (col_st == "STOPPED" and mkt_closed) else col_st
        db_st = snap.persistence_health_state or "UNKNOWN"
        j_st = "ERROR" if (journal and journal.error) else ("HEALTHY" if journal else "UNKNOWN")
        dec_st = "HISTORICAL" if (mkt_closed and decision and decision.history) else ("HEALTHY" if decision else "UNKNOWN")

        self._nodes = {
            "QORVEX Desktop": {"state": "RUNNING", "pid": str(os.getpid()), "conn": "LOCAL_UI", "checked_at": ref_ts, "reason": "PySide6 UI"},
            "Engine API": {"state": eng_conn, "pid": eng_pid, "conn": "127.0.0.1:8765" if eng_pid != "N/A" else "LOCAL", "checked_at": ref_ts, "reason": snap.trading_engine_status},
            "Paper Engine": {"state": paper.session_state if paper else eng_conn, "pid": eng_pid, "conn": paper.controller_state if paper else "NONE", "checked_at": ref_ts, "reason": f"Session {paper.session_state}" if paper else snap.trading_engine_status},
            "PostgreSQL": {"state": db_st, "pid": "N/A", "conn": "ENABLED" if snap.persistence_enabled else "OFF", "checked_at": ref_ts, "reason": snap.last_persistence_error or f"{snap.persisted_candles} candles"},
            "Collector": {"state": col_st, "pid": "N/A", "conn": snap.market_data_connection, "checked_at": ref_ts, "reason": col_reason},
            "Supervisor": {"state": snap.supervisor_state or "UNKNOWN", "pid": "N/A", "conn": f"Attempts={snap.recovery_attempt_count}", "checked_at": ref_ts, "reason": snap.last_recovery_event},
            "Journal": {"state": j_st, "pid": "N/A", "conn": "READ_ONLY", "checked_at": ref_ts, "reason": journal.journal_path if journal else "data/paper_session.sqlite"},
            "SQLite": {"state": j_st, "pid": "N/A", "conn": "FILE", "checked_at": ref_ts, "reason": f"{len(journal.trades) if journal else 0} trades"},
            "Decision Engine": {"state": dec_st, "pid": eng_pid, "conn": decision.current.final_decision if decision else "NONE", "checked_at": ref_ts, "reason": "Historical only (market closed)" if mkt_closed else "Active"},
        }

        for svc, btn in self._ribbon_buttons.items():
            st = self._nodes.get(svc, {}).get("state", "UNKNOWN")
            bg, bdr, fg = badge_palette(st)
            btn.setText(f"{svc}\n{st}")
            btn.setToolTip(f"{svc}: {st} | Checked {ref_ts} | {self._nodes.get(svc, {}).get('reason', '')}")
            btn.setStyleSheet(f"background:{bg}; border:1px solid {bdr}; color:{fg}; font-size:10px; font-weight:700; padding:3px;")

        self._select_service(self._selected_service)

        telemetry = getattr(snap, "collector_telemetry", None)
        self.tab_infra_matrix.set_entries(
            [
                ("PostgreSQL", db_st, db_st),
                ("Collector", f"{col_st} ({col_reason})", "NEUTRAL" if (col_st == "STOPPED" and mkt_closed) else col_st),
                ("Supervisor", f"{snap.supervisor_state} (Att: {snap.recovery_attempt_count})", snap.supervisor_state),
                ("API Link", snap.trading_engine_status, eng_conn),
                ("Persistence Health",
                 "DISABLED" if snap.persistence_enabled is False else (snap.persistence_health_state or "UNKNOWN"),
                 "NEUTRAL" if snap.persistence_enabled is False else snap.persistence_health_state),
                ("Persistence Error",
                 self._redact_msg(snap.last_persistence_error) if snap.last_persistence_error else "NONE",
                 "CRITICAL" if snap.last_persistence_error else None),
                *_telemetry_infra_rows(telemetry),
            ]
        )
        self.tab_engine_matrix.set_entries(
            [
                ("Engine State", paper.session_state if paper else snap.trading_engine_status, None),
                ("Heartbeat", ref_ts, None),
                ("Decision Cycles", f"{len(decision.history) if decision else 0} ({'HIST' if mkt_closed else 'LIVE'})", None),
                ("Risk / Exec Gate", f"{paper.risk_decision if paper else 'N/A'} | REAL=False", "CRITICAL"),
            ]
        )
        engine_src = "UNAVAILABLE"
        engine_fresh = "UNAVAILABLE"
        engine_last = "NOT AVAILABLE"
        engine_bar_src = "UNAVAILABLE"
        if self._read_bars_fn is not None:
            try:
                bars_snap = self._read_bars_fn("1m")
                engine_src = str(bars_snap.source or "UNAVAILABLE")
                engine_bar_src = str(bars_snap.bar_source or "UNAVAILABLE")
                engine_fresh = str(bars_snap.freshness or "UNAVAILABLE")
                engine_last = str(bars_snap.last_bar_at or "NOT AVAILABLE")
            except Exception:  # noqa: BLE001
                engine_src = "UNAVAILABLE"
        tick_fresh, tick_kind = _classify_data_freshness(snap)
        self.tab_mkt_matrix.set_entries(
            [
                ("Latest 1m Bar", snap.latest_1m_timestamp, None),
                ("Latest 5m Bar", snap.latest_5m_timestamp, None),
                ("Freshness", f"{_quote_freshness_display(snap)} (DB healthy != fresh bars)", tick_kind),
                ("Provenance", snap.market_data_source or "UNAVAILABLE", "WARN" if not snap.market_data_source or snap.market_data_source == "UNAVAILABLE" else None),
                ("Candle Source", snap.candle_source or "UNAVAILABLE", "WARN" if not snap.candle_source or snap.candle_source == "UNAVAILABLE" else None),
                ("Engine Last 1m", engine_last, "WARN" if engine_last in {"NOT AVAILABLE", "UNAVAILABLE"} else None),
                ("Engine Bars", f"{engine_src} ({engine_bar_src})", "WARN" if engine_src == "UNAVAILABLE" else None),
                ("Engine Freshness", engine_fresh, "CRITICAL" if engine_fresh != "FRESH" else "OK"),
                ("Kite Persist", "DISABLED — TRANSIENT_KITE_MEMORY (status persistence_enabled is in-memory writes)", "OK"),
                ("Exec Eligibility", _exec_eligibility_text(snap, engine_freshness=engine_fresh), "CRITICAL"),
                ("Market Session", f"{snap.market_session_status} (Last tick: {snap.last_tick_at})", None),
                ("Feed Status", _feed_status_text(snap), _feed_kind(snap)),
                ("Data Quality", snap.data_quality_detail, _quality_kind(snap)),
                ("Reconciliation", snap.reconciliation_health_state, snap.reconciliation_health_state),
                *_admission_rows(snap),
                *_telemetry_market_rows(telemetry),
            ]
        )
        self.tab_safety_matrix.set_entries(
            [
                ("Owner Risk", f"Approved={risk.owner_approved if risk else 'UNKNOWN'}", "OK" if (risk and risk.owner_approved) else "AMBER"),
                ("Runtime Confirm", _runtime_risk_label(paper.risk_confirmed if paper else None), "OK" if (paper and paper.risk_confirmed) else "AMBER"),
                ("Execution Gates", f"REAL={snap.real_execution_available} | MUT={snap.order_mutation_enabled}", "CRITICAL"),
                ("Data / Options", "NIFTY INDEX ONLY | OPTIONS: DEFERRED", "AMBER"),
                *_execution_readiness_rows(snap),
                *_account_overview_rows(snap),
                *_unified_health_rows(snap),
            ]
        )
        fails = ", ".join(snap.health_reasons) if snap.health_reasons else "NONE"
        self.tab_diag_matrix.set_entries(
            [
                ("Failed Checks", fails, "AMBER" if fails != "NONE" else "OK"),
                ("Expected vs Obs", f"Market={snap.market_session_status} vs Collector={col_st}", None),
                ("Persist Error",
                 self._redact_msg(snap.last_persistence_error) if snap.last_persistence_error else "NONE",
                 "CRITICAL" if snap.last_persistence_error else None),
                ("Guidance", "Observational only; manual Kite renewal if session expired.", None),
                *_telemetry_diag_rows(telemetry),
            ]
        )

        cur_src = self.src_combo.currentText()
        sources = sorted({e.source for e in snap.recent_events if e.source})
        self.src_combo.blockSignals(True)
        self.src_combo.clear()
        self.src_combo.addItem("ALL")
        self.src_combo.addItems(sources)
        if cur_src in sources:
            self.src_combo.setCurrentText(cur_src)
        self.src_combo.blockSignals(False)
        self._apply_event_filters()


class SettingsScreen(QWidget):
    """Screen 10: Personalisation & Environment Studio (Three-Part Studio)."""

    _CATEGORIES: tuple[str, ...] = (
        "Appearance",
        "Typography",
        "Chart Preferences",
        "Workspace Behaviour",
        "Notifications",
        "Data Display",
        "Startup & Launch",
        "Environment & Diagnostics",
        "About QORVEX",
    )

    def __init__(
        self,
        *,
        refresh_interval_ms: int,
        brand_font: str,
        brand_font_loaded: bool,
        brand_font_status: str,
        ui_font: str,
        mono_font: str,
        has_inter: bool,
        has_mono: bool,
        on_save_refresh: Callable[[int], None] | None = None,
        preferences: object | None = None,
        on_save_preferences: Callable[[object], None] | None = None,
        on_refresh_diagnostics: Callable[[], dict[str, str]] | None = None,
        project_root: Path | None = None,
        preferences_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        from src.desktop_app.models import NAV_SECTIONS
        from src.desktop_app.preferences import UiPreferences

        self._on_save_refresh = on_save_refresh
        self._on_save_preferences = on_save_preferences
        self._on_refresh_diagnostics = on_refresh_diagnostics
        self._project_root = Path(project_root) if project_root is not None else Path.cwd()
        self._preferences_path = Path(preferences_path) if preferences_path is not None else (self._project_root / "config" / "operator" / "ui_preferences.json")
        self._brand_font = brand_font
        self._ui_font = ui_font
        self._mono_font = mono_font
        self._brand_font_loaded = brand_font_loaded
        self._brand_font_status = brand_font_status
        self._has_inter = has_inter
        self._has_mono = has_mono

        if isinstance(preferences, UiPreferences):
            self._committed_prefs = preferences
        else:
            self._committed_prefs = UiPreferences(refresh_interval_ms=refresh_interval_ms)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        root.addWidget(
            _screen_header(
                "Personalisation & Environment Studio",
                "Appearance, typography, chart display, notifications, startup paths & environment diagnostics",
            )
        )

        # Three-Part Studio: Left Nav Rail | Centre Configuration Canvas | Right Live Preview
        studio = QSplitter(Qt.Orientation.Horizontal)
        studio.setHandleWidth(3)

        # LEFT: Settings Navigation Rail
        nav_panel = QorvexPanel("SETTINGS CATEGORIES", "STUDIO")
        nav_panel.setMinimumWidth(195)
        nav_panel.setMaximumWidth(235)
        self.nav_list = QListWidget()
        self.nav_list.addItems(list(self._CATEGORIES))
        self.nav_list.setCurrentRow(0)
        self.nav_list.setStyleSheet(
            f"QListWidget {{ background: {QORVEX_COLORS['bg_navy']}; border: none; color: {QORVEX_COLORS['silver']}; font-size: 11px; }}"
            f"QListWidget::item {{ padding: 7px 10px; border-radius: 3px; }}"
            f"QListWidget::item:selected {{ background: {QORVEX_COLORS['bg_surface_alt']}; color: {QORVEX_COLORS['gold']}; font-weight: 700; border-left: 2px solid {QORVEX_COLORS['gold']}; }}"
        )
        self.nav_list.currentRowChanged.connect(self._on_category_changed)
        nav_panel.body_layout.addWidget(self.nav_list, 1)
        self.lbl_boundary_note = QLabel("Risk policy & broker auth remain outside Settings.")
        self.lbl_boundary_note.setObjectName("MutedText")
        self.lbl_boundary_note.setWordWrap(True)
        nav_panel.body_layout.addWidget(self.lbl_boundary_note)
        studio.addWidget(nav_panel)

        # CENTRE: Configuration Canvas + Lifecycle Bar
        centre_wrap = QWidget()
        c_lay = QVBoxLayout(centre_wrap)
        c_lay.setContentsMargins(0, 0, 0, 0)
        c_lay.setSpacing(6)

        self.canvas_panel = QorvexPanel("CONFIGURATION CANVAS", "LOCAL_PREFS")
        self.canvas_stack = QStackedWidget()
        self.canvas_stack.setStyleSheet(
            f"QLabel, QCheckBox {{ color: {QORVEX_COLORS['silver']}; background: transparent; }} "
            f"QLabel#MutedText {{ color: {QORVEX_COLORS['muted']}; }}"
        )
        self.canvas_panel.body_layout.addWidget(self.canvas_stack, 1)
        c_lay.addWidget(self.canvas_panel, 1)

        # 1. Appearance
        p_app = QWidget()
        g_app = QGridLayout(p_app)
        g_app.setSpacing(8)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["Midnight Navy (Active)"])
        self.theme_combo.setToolTip("Midnight Navy is the only supported theme; additional themes are future capability.")
        self.density_combo = QComboBox()
        self.density_combo.addItems(["Compact", "Comfortable"])
        self.density_combo.currentTextChanged.connect(self._on_field_edited)
        g_app.addWidget(QLabel("Active Theme:"), 0, 0)
        g_app.addWidget(self.theme_combo, 0, 1)
        g_app.addWidget(QLabel("Accent Token:"), 1, 0)
        g_app.addWidget(QLabel(f"Champagne Gold ({QORVEX_COLORS['gold']}) — Locked Brand"), 1, 1)
        g_app.addWidget(QLabel("Interface Density:"), 2, 0)
        g_app.addWidget(self.density_combo, 2, 1)
        g_app.addWidget(QLabel("Future Themes:"), 3, 0)
        lbl_ft = QLabel("Additional themes not implemented in this release.")
        lbl_ft.setObjectName("MutedText")
        g_app.addWidget(lbl_ft, 3, 1)
        g_app.setRowStretch(4, 1)
        self.canvas_stack.addWidget(p_app)

        # 2. Typography
        p_typo = QWidget()
        l_typo = QVBoxLayout(p_typo)
        self.display_matrix = KeyValueMatrix(columns=1)
        font_note = "Inter & IBM Plex Mono active" if (has_inter and has_mono) else "Fallback active (Segoe UI & Consolas)"
        self.display_matrix.set_entries(
            [
                ("Product", "QORVEX — Autonomous Trading System", None),
                ("Presentation", "PySide6 Institutional Workstation", None),
                ("Tagline", "Autonomy built on quantitative intelligence.", None),
                ("UI Refresh", f"{self._committed_prefs.refresh_interval_ms} ms", None),
                ("Brand Font", f"{brand_font} ({brand_font_status})", "OK" if brand_font_loaded else "AMBER"),
                ("UI / Mono Fonts", f"{ui_font} / {mono_font}", None),
                ("System Font Status", font_note, "OK" if (has_inter and has_mono) else "AMBER"),
            ]
        )
        l_typo.addWidget(self.display_matrix)
        lbl_no_dl = QLabel("Bundled font assets only — external font downloads disabled.")
        lbl_no_dl.setObjectName("MutedText")
        l_typo.addWidget(lbl_no_dl)
        l_typo.addStretch(1)
        self.canvas_stack.addWidget(p_typo)

        # 3. Chart Preferences
        p_chart = QWidget()
        g_chart = QGridLayout(p_chart)
        g_chart.setSpacing(8)
        self.tf_combo = QComboBox()
        self.tf_combo.addItems(["5m", "1m"])
        self.tf_combo.currentTextChanged.connect(self._on_field_edited)
        self.chk_crosshair = QCheckBox("Show OHLC Crosshair on hover")
        self.chk_crosshair.stateChanged.connect(self._on_field_edited)
        self.chk_grid = QCheckBox("Show price/time grid lines")
        self.chk_grid.stateChanged.connect(self._on_field_edited)
        self.chk_vol = QCheckBox("Show Volume Overlay (DISABLED: NIFTY index has zero volume)")
        self.chk_vol.setEnabled(False)
        g_chart.addWidget(QLabel("Default Timeframe:"), 0, 0)
        g_chart.addWidget(self.tf_combo, 0, 1)
        g_chart.addWidget(QLabel("Crosshair:"), 1, 0)
        g_chart.addWidget(self.chk_crosshair, 1, 1)
        g_chart.addWidget(QLabel("Chart Grid:"), 2, 0)
        g_chart.addWidget(self.chk_grid, 2, 1)
        g_chart.addWidget(QLabel("Volume Overlay:"), 3, 0)
        g_chart.addWidget(self.chk_vol, 3, 1)
        lbl_ch_note = QLabel("Presentation only; never alters strategy timeframes or signal calculations.")
        lbl_ch_note.setObjectName("MutedText")
        g_chart.addWidget(lbl_ch_note, 4, 0, 1, 2)
        g_chart.setRowStretch(5, 1)
        self.canvas_stack.addWidget(p_chart)

        # 4. Workspace Behaviour
        p_ws = QWidget()
        g_ws = QGridLayout(p_ws)
        g_ws.setSpacing(8)
        self.refresh_edit = QLineEdit(str(self._committed_prefs.refresh_interval_ms))
        self.refresh_edit.setFixedWidth(110)
        self.refresh_edit.textChanged.connect(self._on_field_edited)
        self.landing_combo = QComboBox()
        self.landing_combo.addItems(list(NAV_SECTIONS))
        self.landing_combo.currentTextChanged.connect(self._on_field_edited)
        self.chk_restore_geom = QCheckBox("Restore window size & position on startup")
        self.chk_restore_geom.stateChanged.connect(self._on_field_edited)
        self.chk_confirm_sensitive = QCheckBox("Require confirmation for sensitive UI actions")
        self.chk_confirm_sensitive.stateChanged.connect(self._on_field_edited)
        g_ws.addWidget(QLabel("Refresh Interval (1000–60000 ms):"), 0, 0)
        g_ws.addWidget(self.refresh_edit, 0, 1)
        g_ws.addWidget(QLabel("Default Landing Page:"), 1, 0)
        g_ws.addWidget(self.landing_combo, 1, 1)
        g_ws.addWidget(QLabel("Window Restoration:"), 2, 0)
        g_ws.addWidget(self.chk_restore_geom, 2, 1)
        g_ws.addWidget(QLabel("Confirmation Prompts:"), 3, 0)
        g_ws.addWidget(self.chk_confirm_sensitive, 3, 1)
        g_ws.setRowStretch(4, 1)
        self.canvas_stack.addWidget(p_ws)

        # 5. Notifications
        p_not = QWidget()
        l_not = QVBoxLayout(p_not)
        self.chk_notify_crit = QCheckBox("Show CRITICAL operational alert banners")
        self.chk_notify_warn = QCheckBox("Show WARNING operational alert banners")
        self.chk_notify_info = QCheckBox("Show INFO status notifications")
        self.chk_notify_sound = QCheckBox("Enable local sound alert chime")
        for cb in (self.chk_notify_crit, self.chk_notify_warn, self.chk_notify_info, self.chk_notify_sound):
            cb.stateChanged.connect(self._on_field_edited)
            l_not.addWidget(cb)
        lbl_not_inv = QLabel("Invariant: Disabling UI notifications NEVER suppresses underlying engine CRITICAL records or logs.")
        lbl_not_inv.setObjectName("MutedText")
        lbl_not_inv.setWordWrap(True)
        l_not.addWidget(lbl_not_inv)
        l_not.addStretch(1)
        self.canvas_stack.addWidget(p_not)

        # 6. Data Display
        p_disp = QWidget()
        g_disp = QGridLayout(p_disp)
        g_disp.setSpacing(8)
        self.ts_fmt_combo = QComboBox()
        self.ts_fmt_combo.addItems(["YYYY-MM-DD HH:MM:SS IST", "ISO-8601 IST", "HH:MM:SS IST"])
        self.ts_fmt_combo.currentTextChanged.connect(self._on_field_edited)
        self.prec_combo = QComboBox()
        self.prec_combo.addItems(["2", "4"])
        self.prec_combo.currentTextChanged.connect(self._on_field_edited)
        self.tbl_dens_combo = QComboBox()
        self.tbl_dens_combo.addItems(["Compact", "Standard"])
        self.tbl_dens_combo.currentTextChanged.connect(self._on_field_edited)
        g_disp.addWidget(QLabel("Currency Formatting:"), 0, 0)
        g_disp.addWidget(QLabel("INR (₹) — Fixed"), 0, 1)
        g_disp.addWidget(QLabel("Display Timezone:"), 1, 0)
        g_disp.addWidget(QLabel("Asia/Kolkata (IST) — Fixed"), 1, 1)
        g_disp.addWidget(QLabel("Timestamp Format:"), 2, 0)
        g_disp.addWidget(self.ts_fmt_combo, 2, 1)
        g_disp.addWidget(QLabel("Decimal Precision:"), 3, 0)
        g_disp.addWidget(self.prec_combo, 3, 1)
        g_disp.addWidget(QLabel("Table Density:"), 4, 0)
        g_disp.addWidget(self.tbl_dens_combo, 4, 1)
        g_disp.setRowStretch(5, 1)
        self.canvas_stack.addWidget(p_disp)

        # 7. Startup & Launch
        p_start = QWidget()
        l_start = QVBoxLayout(p_start)
        self.launch_matrix = KeyValueMatrix(columns=1)
        self.launch_matrix.set_entries(
            [
                ("Primary Launch", ".venv\\Scripts\\python.exe -m src.qorvex_ui", None),
                ("PowerShell Script", ".\\scripts\\launch_nifty_desktop.ps1", None),
                ("Python Environment", str(self._project_root / ".venv" / "Scripts" / "python.exe"), None),
                ("Project Directory", str(self._project_root), None),
                ("Engine API Address", "http://127.0.0.1:8765", None),
                ("UI Preferences File", str(self._preferences_path), None),
                ("Risk Config File", str(self._project_root / "config" / "operator" / "desk_config.json"), None),
                ("Process Separation", "Desktop UI != Engine != Collector != Broker Auth", "MOCK"),
            ]
        )
        l_start.addWidget(self.launch_matrix)
        cp_row = QHBoxLayout()
        self.btn_copy_launch = QPushButton("Copy Launch Command")
        self.btn_copy_launch.setObjectName("SecondaryBtn")
        self.btn_copy_launch.clicked.connect(lambda: self._copy_text(".venv\\Scripts\\python.exe -m src.qorvex_ui", "Launch command"))
        self.btn_copy_prefs_path = QPushButton("Copy Prefs Path")
        self.btn_copy_prefs_path.setObjectName("GhostBtn")
        self.btn_copy_prefs_path.clicked.connect(lambda: self._copy_text(str(self._preferences_path), "Preferences path"))
        cp_row.addWidget(self.btn_copy_launch)
        cp_row.addWidget(self.btn_copy_prefs_path)
        cp_row.addStretch(1)
        l_start.addLayout(cp_row)
        l_start.addStretch(1)
        self.canvas_stack.addWidget(p_start)

        # 8. Environment & Diagnostics
        p_env = QWidget()
        l_env = QVBoxLayout(p_env)
        self.env_matrix = KeyValueMatrix(columns=1)
        l_env.addWidget(self.env_matrix)
        self.btn_refresh_diag = QPushButton("↻ Refresh Diagnostics")
        self.btn_refresh_diag.setObjectName("SecondaryBtn")
        self.btn_refresh_diag.clicked.connect(self.refresh_diagnostics)
        l_env.addWidget(self.btn_refresh_diag)
        l_env.addStretch(1)
        self.canvas_stack.addWidget(p_env)

        # 9. About QORVEX
        p_about = QWidget()
        l_about = QVBoxLayout(p_about)
        self.about_matrix = KeyValueMatrix(columns=1)
        self.about_matrix.set_entries(
            [
                ("Product", "QORVEX — Autonomous Trading System", "GOLD"),
                ("Tagline", "Autonomy built on quantitative intelligence.", None),
                ("Presentation", "PySide6 Institutional Quantitative Terminal", None),
                ("Data Scope", "NIFTY INDEX DATA ONLY (OPTIONS ACCESS: NOT ENABLED)", "AMBER"),
                ("Execution Safety", "REAL_EXECUTION_AVAILABLE=False | order_mutation_enabled=False", "CRITICAL"),
            ]
        )
        l_about.addWidget(self.about_matrix)
        l_about.addStretch(1)
        self.canvas_stack.addWidget(p_about)

        # Lifecycle Action Bar
        act_panel = QorvexPanel("PREFERENCE LIFECYCLE", "VALIDATED_SAVE")
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.lbl_pref_state = StatusBadge("SAVED", "OK")
        self.btn_save_prefs = QPushButton("Apply && Save Preferences")
        self.btn_save_prefs.setObjectName("PrimaryGoldBtn")
        self.btn_save_prefs.clicked.connect(self._save_preferences)
        self.btn_cancel_prefs = QPushButton("Cancel Changes")
        self.btn_cancel_prefs.setObjectName("GhostBtn")
        self.btn_cancel_prefs.clicked.connect(self._cancel_changes)
        self.btn_reset_prefs = QPushButton("Reset Defaults...")
        self.btn_reset_prefs.setObjectName("SecondaryBtn")
        self.btn_reset_prefs.clicked.connect(self._reset_defaults_prompt)
        act_row.addWidget(self.lbl_pref_state)
        act_row.addWidget(self.btn_save_prefs)
        act_row.addWidget(self.btn_cancel_prefs)
        act_row.addWidget(self.btn_reset_prefs)
        act_row.addStretch(1)
        act_panel.body_layout.addLayout(act_row)
        self.lbl_prefs_feedback = QLabel("")
        self.lbl_prefs_feedback.setObjectName("MonoValue")
        self.lbl_prefs_feedback.setWordWrap(True)
        act_panel.body_layout.addWidget(self.lbl_prefs_feedback)
        c_lay.addWidget(act_panel)
        studio.addWidget(centre_wrap)

        # RIGHT: Live Preview / Context Panel
        self.preview_panel = QorvexPanel("LIVE PREVIEW & CONTEXT (ISOLATED)", "NON_MUTATING")
        self.preview_panel.setMinimumWidth(300)
        self.lbl_preview_hdr = QLabel("Proposed Appearance & Typography")
        self.lbl_preview_hdr.setObjectName("PanelTitle")
        self.preview_panel.body_layout.addWidget(self.lbl_preview_hdr)
        self.preview_matrix = KeyValueMatrix(columns=1)
        self.preview_panel.body_layout.addWidget(self.preview_matrix)
        self.lbl_preview_sample = QLabel("")
        self.lbl_preview_sample.setObjectName("MonoValue")
        self.lbl_preview_sample.setWordWrap(True)
        self.preview_panel.body_layout.addWidget(self.lbl_preview_sample)
        self.preview_panel.body_layout.addStretch(1)
        studio.addWidget(self.preview_panel)

        studio.setSizes([215, 760, 365])
        root.addWidget(studio, 1)

        self._load_controls_from_prefs(self._committed_prefs)
        self.refresh_diagnostics()
        self._update_preview()

    def _copy_text(self, text: str, label: str) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(text)
        self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
        self.lbl_prefs_feedback.setText(f"[COPIED] {label} copied to clipboard.")

    def _on_category_changed(self, row: int) -> None:
        if 0 <= row < self.canvas_stack.count():
            self.canvas_stack.setCurrentIndex(row)
        self._update_preview()

    def _load_controls_from_prefs(self, prefs: object) -> None:
        widgets = (
            self.density_combo,
            self.tf_combo,
            self.chk_crosshair,
            self.chk_grid,
            self.refresh_edit,
            self.landing_combo,
            self.chk_restore_geom,
            self.chk_confirm_sensitive,
            self.chk_notify_crit,
            self.chk_notify_warn,
            self.chk_notify_info,
            self.chk_notify_sound,
            self.ts_fmt_combo,
            self.prec_combo,
            self.tbl_dens_combo,
        )
        for w in widgets:
            w.blockSignals(True)
        self.density_combo.setCurrentText(str(getattr(prefs, "density", "Compact")))
        self.tf_combo.setCurrentText(str(getattr(prefs, "default_timeframe", "5m")))
        self.chk_crosshair.setChecked(bool(getattr(prefs, "show_crosshair", True)))
        self.chk_grid.setChecked(bool(getattr(prefs, "show_grid", True)))
        self.refresh_edit.setText(str(getattr(prefs, "refresh_interval_ms", 5000)))
        self.landing_combo.setCurrentText(str(getattr(prefs, "default_landing_section", "Dashboard")))
        self.chk_restore_geom.setChecked(bool(getattr(prefs, "restore_window_geometry", True)))
        self.chk_confirm_sensitive.setChecked(bool(getattr(prefs, "confirm_sensitive_actions", True)))
        self.chk_notify_crit.setChecked(bool(getattr(prefs, "notify_critical", True)))
        self.chk_notify_warn.setChecked(bool(getattr(prefs, "notify_warning", True)))
        self.chk_notify_info.setChecked(bool(getattr(prefs, "notify_info", False)))
        self.chk_notify_sound.setChecked(bool(getattr(prefs, "notify_sound", False)))
        self.ts_fmt_combo.setCurrentText(str(getattr(prefs, "timestamp_format", "YYYY-MM-DD HH:MM:SS IST")))
        self.prec_combo.setCurrentText(str(getattr(prefs, "decimal_precision", 2)))
        self.tbl_dens_combo.setCurrentText(str(getattr(prefs, "table_density", "Compact")))
        for w in widgets:
            w.blockSignals(False)
        self.lbl_pref_state.set_status("SAVED", "OK")

    def _build_proposed_prefs(self) -> tuple[object | None, str | None]:
        from src.desktop_app.preferences import UiPreferences

        raw = self.refresh_edit.text().strip()
        try:
            interval = int(raw)
        except ValueError:
            return None, "[INVALID] Refresh interval must be an integer (1000–60000 ms)."
        if interval < 1000 or interval > 60000:
            return None, "[INVALID] Refresh interval must be between 1000 and 60000 ms."

        return (
            UiPreferences(
                window_geometry=self._committed_prefs.window_geometry,
                last_section=self._committed_prefs.last_section,
                refresh_interval_ms=interval,
                theme="Midnight Navy",
                density=self.density_combo.currentText(),
                default_timeframe=self.tf_combo.currentText(),
                show_crosshair=self.chk_crosshair.isChecked(),
                show_grid=self.chk_grid.isChecked(),
                default_landing_section=self.landing_combo.currentText(),
                restore_window_geometry=self.chk_restore_geom.isChecked(),
                confirm_sensitive_actions=self.chk_confirm_sensitive.isChecked(),
                notify_critical=self.chk_notify_crit.isChecked(),
                notify_warning=self.chk_notify_warn.isChecked(),
                notify_info=self.chk_notify_info.isChecked(),
                notify_sound=self.chk_notify_sound.isChecked(),
                timestamp_format=self.ts_fmt_combo.currentText(),
                decimal_precision=int(self.prec_combo.currentText()),
                table_density=self.tbl_dens_combo.currentText(),
            ),
            None,
        )

    def _on_field_edited(self) -> None:
        proposed, err = self._build_proposed_prefs()
        if err:
            self.lbl_pref_state.set_status("INVALID VALUE", "CRITICAL")
        elif proposed != self._committed_prefs:
            self.lbl_pref_state.set_status("UNSAVED CHANGES", "AMBER")
        else:
            self.lbl_pref_state.set_status("SAVED", "OK")
        self._update_preview()

    def _update_preview(self) -> None:
        cat = self.nav_list.currentItem().text() if self.nav_list.currentItem() else "Appearance"
        self.lbl_preview_hdr.setText(f"Live Preview: {cat}")
        proposed, err = self._build_proposed_prefs()
        prec = int(self.prec_combo.currentText())
        sample_price = f"25,805.{'75' if prec == 2 else '7500'}"
        ts_fmt = self.ts_fmt_combo.currentText()
        sample_ts = "15:25:00 IST" if ts_fmt == "HH:MM:SS IST" else ("2026-12-19T15:25:00+05:30" if ts_fmt == "ISO-8601 IST" else "2026-12-19 15:25:00 IST")
        self.preview_matrix.set_entries(
            [
                ("Theme / Density", f"Midnight Navy / {self.density_combo.currentText()}", None),
                ("Brand / Mono", f"{self._brand_font} / {self._mono_font}", None),
                ("Market Price", sample_price, "GOLD"),
                ("Timestamp", sample_ts, None),
                ("Default TF / Grid", f"{self.tf_combo.currentText()} / Grid={self.chk_grid.isChecked()}", None),
                ("Applied Refresh", f"{self._committed_prefs.refresh_interval_ms} ms", None),
            ]
        )
        if err:
            self.lbl_preview_sample.setText(f"Validation Warning: {err} (Live app unchanged until valid Apply).")
        else:
            self.lbl_preview_sample.setText(
                f"Preview isolated: proposed refresh={proposed.refresh_interval_ms if proposed else '--'} ms, "
                f"landing={self.landing_combo.currentText()}. Active runtime uses {self._committed_prefs.refresh_interval_ms} ms until Apply."
            )

    def _cancel_changes(self) -> None:
        self._load_controls_from_prefs(self._committed_prefs)
        self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['muted']};")
        self.lbl_prefs_feedback.setText("Unsaved preference edits cancelled.")
        self._update_preview()

    def _reset_defaults_prompt(self, *, confirmed: bool | None = None) -> None:
        from src.desktop_app.preferences import UiPreferences

        if confirmed is None:
            reply = QMessageBox.question(
                self,
                "Reset UI Preferences",
                "Reset all UI preferences to QORVEX defaults?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            confirmed = reply == QMessageBox.StandardButton.Yes
        if not confirmed:
            return
        defaults = UiPreferences(window_geometry=self._committed_prefs.window_geometry, last_section=self._committed_prefs.last_section)
        self._load_controls_from_prefs(defaults)
        self.lbl_pref_state.set_status("UNSAVED CHANGES", "AMBER")
        self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['gold']};")
        self.lbl_prefs_feedback.setText("Defaults loaded into editor. Click 'Apply & Save Preferences' to persist.")
        self._update_preview()

    def refresh_diagnostics(self) -> None:
        import os
        import platform
        import sys

        extra = self._on_refresh_diagnostics() if callable(self._on_refresh_diagnostics) else {}
        risk_path = self._project_root / "config" / "operator" / "desk_config.json"
        self.env_matrix.set_entries(
            [
                ("Python Version", sys.version.split()[0], None),
                ("OS / Platform", f"{platform.system()} {platform.release()}", None),
                ("Virtualenv", os.environ.get("VIRTUAL_ENV") or sys.prefix, None),
                ("Project Path", str(self._project_root), None),
                ("Loaded Fonts", f"{self._brand_font} ({self._brand_font_status})", "OK" if self._brand_font_loaded else "AMBER"),
                ("Risk Config File", "AVAILABLE" if risk_path.exists() else "MISSING", "OK" if risk_path.exists() else "AMBER"),
                ("Prefs File", "AVAILABLE" if self._preferences_path.exists() else "DEFAULT (not saved)", "OK" if self._preferences_path.exists() else "AMBER"),
                ("Engine / DB", extra.get("engine_db", "Check Operations Command Centre"), None),
            ]
        )

    def set_refresh_interval(self, interval_ms: int) -> None:
        self.refresh_edit.blockSignals(True)
        self.refresh_edit.setText(str(interval_ms))
        self.refresh_edit.blockSignals(False)
        lbl = self.display_matrix._cells.get("UI Refresh")
        if lbl is not None:
            lbl.setText(f"{interval_ms} ms")

    def _save_preferences(self) -> None:
        proposed, err = self._build_proposed_prefs()
        if err or proposed is None:
            self.lbl_pref_state.set_status("INVALID VALUE", "CRITICAL")
            self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_prefs_feedback.setText(err or "[INVALID] Invalid preferences.")
            return
        try:
            if callable(self._on_save_preferences):
                self._on_save_preferences(proposed)
            elif callable(self._on_save_refresh):
                self._on_save_refresh(proposed.refresh_interval_ms)
        except Exception as exc:  # noqa: BLE001
            self.lbl_pref_state.set_status("APPLY FAILED", "CRITICAL")
            self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['crimson']};")
            self.lbl_prefs_feedback.setText(f"[ERROR] Failed to save preferences: {exc}")
            return
        self._committed_prefs = proposed
        self.set_refresh_interval(proposed.refresh_interval_ms)
        self.lbl_pref_state.set_status("SAVED", "OK")
        self.lbl_prefs_feedback.setStyleSheet(f"color: {QORVEX_COLORS['emerald']};")
        self.lbl_prefs_feedback.setText(f"[SAVED] Preferences applied and persisted ({proposed.refresh_interval_ms} ms).")
        self._update_preview()
