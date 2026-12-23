"""Operational presentation for the NIFTY desk: one dashboard over feed, reconciliation,
collector, database, and paper-position state.

Reconciliation and collector health come from src/desk_ops/health.py, which reads the existing
status interfaces. Severity: CRITICAL (the desk cannot safely operate), WARNING (degraded or
unknown). Each alert code appears once. UNKNOWN is never shown as healthy: an overall HEALTHY
requires every subsystem to be known and free of alerts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FEED_UNKNOWN, age_seconds
from src.desk_ops.health import (  # noqa: F401 - re-exported for callers
    CRITICAL,
    HEALTHY,
    UNKNOWN,
    WARNING,
    Alert,
    CollectorView,
    ReconciliationView,
    collector_view_for,
    reconciliation_view,
)

__all__ = ["Alert", "CRITICAL", "WARNING", "Dashboard", "build_dashboard"]


@dataclass(frozen=True)
class Dashboard:
    as_of: datetime
    mode: str
    overall: str
    alerts: tuple[Alert, ...]
    unknown_subsystems: tuple[str, ...]
    underlying_state: str
    options_state: str
    stale_quotes: int | None
    missing_candles: int | None
    reconciliation: ReconciliationView
    collector: CollectorView
    database: str
    rejections: int | None
    open_position: str | None
    daily_loss: Decimal | None
    trades_today: int | None
    # M13: redacted options market-data gate status (None when unused / synthetic path).
    options_market: dict | None = None

    @property
    def has_critical(self) -> bool:
        return any(a.severity == CRITICAL for a in self.alerts)


def _missing_bar_count(timestamps: list[datetime], step_minutes: int) -> int:
    """Gaps in a sorted run of bars, counted as the number of missing intervals."""
    missing = 0
    for prev, cur in zip(timestamps, timestamps[1:]):
        gap = (cur - prev).total_seconds() / 60
        if gap > step_minutes:
            missing += int(round(gap / step_minutes)) - 1
    return missing


def _dedupe(alerts: list[Alert]) -> tuple[Alert, ...]:
    seen: dict[str, Alert] = {}
    for alert in alerts:
        seen.setdefault(alert.code, alert)
    return tuple(seen.values())


def build_dashboard(runtime, now: datetime, *, timeframe_minutes: int = 5, count: int = 12) -> Dashboard:
    alerts: list[Alert] = []
    cfg = runtime.config
    unknown: list[str] = []

    u = runtime.underlying.status(now)
    o = runtime.options.status(now)
    if u.state == FEED_DISCONNECTED:
        alerts.append(Alert(CRITICAL, "UNDERLYING_FEED_DISCONNECTED", "underlying feed is disconnected"))
    elif u.state == FEED_UNKNOWN:
        alerts.append(Alert(WARNING, "UNDERLYING_FEED_UNKNOWN", "underlying feed state unknown"))
        unknown.append("underlying_feed")
    if o.state == FEED_DISCONNECTED:
        alerts.append(Alert(CRITICAL, "OPTIONS_FEED_DISCONNECTED", "options feed is disconnected"))
    elif o.state == FEED_UNKNOWN:
        alerts.append(Alert(WARNING, "OPTIONS_FEED_UNKNOWN", "options feed state unknown"))
        unknown.append("options_feed")

    options_market = None
    last_status = getattr(runtime, "last_options_market_status", None)
    if callable(last_status):
        options_market = last_status()
    if options_market is None:
        assess = getattr(runtime.options, "assess", None)
        if callable(assess):
            try:
                assessment = assess(now)
                to_dict = getattr(assessment, "to_status_dict", None)
                options_market = to_dict() if callable(to_dict) else None
            except Exception:  # noqa: BLE001 - dashboard must not crash on assess failure
                options_market = None
    if options_market is not None and not options_market.get("allowed", True):
        detail = options_market.get("reason_detail") or options_market.get("reason_code") or "options market gate blocked"
        code = str(options_market.get("reason_code") or "OPTIONS_MARKET_GATE_BLOCKED")
        alerts.append(Alert(WARNING, code, str(detail)))

    bars = runtime.underlying.latest_bars(now, count) if u.state == FEED_CONNECTED else []
    missing = None
    if bars:
        missing = _missing_bar_count([b.timestamp for b in bars], timeframe_minutes)
        if cfg.max_underlying_age_seconds is None:
            alerts.append(Alert(WARNING, "UNDERLYING_THRESHOLD_UNCONFIGURED", "max underlying age not configured"))
        else:
            # Freshness runs from when the last candle completes, not from its open time.
            completed_at = bars[-1].timestamp + timedelta(minutes=timeframe_minutes)
            age = age_seconds(completed_at, now)
            if age is None or age > cfg.max_underlying_age_seconds:
                alerts.append(Alert(WARNING, "UNDERLYING_STALE", f"last candle completed {age}s ago"))
        if missing:
            alerts.append(Alert(WARNING, "MISSING_CANDLES", f"{missing} candle(s) missing in last {count} bars"))

    snap = runtime.options.snapshot(now) if o.state == FEED_CONNECTED else None
    stale_quotes: int | None = None
    if snap is not None and snap.rows:
        if cfg.max_quote_age_seconds is None:
            alerts.append(Alert(WARNING, "QUOTE_THRESHOLD_UNCONFIGURED", "max quote age not configured"))
        else:
            stale_quotes = sum(
                1 for r in snap.rows
                if r.quote is None or (age_seconds(r.quote.quote_time, now) or 0) > cfg.max_quote_age_seconds
            )
            if stale_quotes:
                alerts.append(Alert(WARNING, "STALE_QUOTES", f"{stale_quotes} stale or missing quote(s)"))

    reconciliation = reconciliation_view(runtime.reconciliation)
    collector = collector_view_for(runtime.collector, now, max_age_seconds=cfg.max_collector_evidence_age_seconds)
    alerts.extend(reconciliation.alerts)
    alerts.extend(collector.alerts)
    if reconciliation.state == UNKNOWN:
        unknown.append("reconciliation")
    if collector.state == UNKNOWN:
        unknown.append("collector")

    database = "OK" if runtime.database_ok else "UNAVAILABLE"
    if not runtime.database_ok:
        alerts.append(Alert(CRITICAL, "DATABASE_UNAVAILABLE", "database not reachable"))

    rejections: int | None = None
    try:
        rejections = sum(1 for c in runtime.ledger.repo.list_candidates() if c["status"] in ("REJECTED", "BLOCKED"))
        if rejections:
            alerts.append(Alert(WARNING, "RISK_REJECTIONS", f"{rejections} rejected or blocked candidate(s)"))
    except Exception:  # noqa: BLE001 - unreadable records are unknown, not zero
        rejections = None

    open_trade = runtime.ledger.open
    open_position = None
    if open_trade is not None:
        open_position = f"{open_trade.trade_id} {open_trade.symbol} qty {open_trade.quantity}"
        if u.state != FEED_CONNECTED or o.state != FEED_CONNECTED:
            alerts.append(Alert(CRITICAL, "OPEN_POSITION_WITHOUT_FEED", "position open while a feed is down"))

    day = now.date().isoformat()
    daily_loss = None
    trades_today = None
    if cfg.risk_settings is None:
        alerts.append(Alert(WARNING, "LIMITS_UNCONFIGURED", "risk settings not configured; no admission"))
    else:
        daily_loss = runtime.ledger.daily_loss(day)
        trades_today = runtime.ledger.trades_today(day)
        if daily_loss >= cfg.risk_settings.daily_loss_ceiling:
            alerts.append(Alert(CRITICAL, "DAILY_LOSS_CEILING_REACHED", f"loss {daily_loss} at ceiling"))
        if trades_today >= cfg.risk_settings.max_trades_per_day:
            alerts.append(Alert(WARNING, "TRADE_LIMIT_REACHED", f"{trades_today} trades today"))

    final_alerts = _dedupe(alerts)
    if any(a.severity == CRITICAL for a in final_alerts):
        overall = CRITICAL
    elif final_alerts or unknown:
        overall = WARNING
    else:
        overall = HEALTHY

    return Dashboard(
        as_of=now, mode=runtime.state, overall=overall, alerts=final_alerts,
        unknown_subsystems=tuple(unknown),
        underlying_state=u.state, options_state=o.state, stale_quotes=stale_quotes,
        missing_candles=missing, reconciliation=reconciliation, collector=collector,
        database=database, rejections=rejections, open_position=open_position,
        daily_loss=daily_loss, trades_today=trades_today,
        options_market=options_market,
    )
