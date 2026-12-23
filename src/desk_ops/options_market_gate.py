"""Fail-closed options market-data gate for DeskRuntime consumption.

Distinguishes transport connectivity from subscription restoration, data health,
snapshot freshness, CE/PE coverage, quote quality, and subscription generation.
Never treats connected transport as healthy market data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.desk_ops.feeds import OptionsChainSnapshot, age_seconds
from src.integrations.kite.options_live_feed import (
    CONN_EXHAUSTED,
    CONN_RECONNECTING,
    CONTRACT_INVALID_BOOK,
    CONTRACT_MISSING,
    CONTRACT_STALE,
    FEED_DISCONNECTED,
)


# Explicit gate codes (stable for reports and blocked traces).
GATE_OK = "OPTIONS_MARKET_OK"
GATE_FEED_NOT_BOUND = "OPTIONS_FEED_NOT_BOUND"
GATE_SHUTDOWN = "OPTIONS_FEED_SHUTDOWN"
GATE_DISCONNECTED = "OPTIONS_FEED_DISCONNECTED"
GATE_RECONNECTING = "OPTIONS_FEED_RECONNECTING"
GATE_EXHAUSTED = "OPTIONS_FEED_RECONNECT_EXHAUSTED"
GATE_SUBSCRIPTIONS = "OPTIONS_SUBSCRIPTIONS_NOT_RESTORED"
GATE_DATA_UNHEALTHY = "OPTIONS_DATA_UNHEALTHY"
GATE_CE_COVERAGE = "OPTIONS_CE_COVERAGE_INSUFFICIENT"
GATE_PE_COVERAGE = "OPTIONS_PE_COVERAGE_INSUFFICIENT"
GATE_INVALID_BOOK = "OPTIONS_QUOTE_INVALID_OR_CROSSED"
GATE_STALE = "OPTIONS_SNAPSHOT_STALE"
GATE_GENERATION = "OPTIONS_SUBSCRIPTION_GENERATION_INVALID"
GATE_SELECTION = "OPTIONS_SELECTION_FAILED"
GATE_SNAPSHOT = "OPTIONS_SNAPSHOT_UNAVAILABLE"
GATE_CONFIG = "OPTIONS_FEED_CONFIG_MISSING"


@dataclass(frozen=True)
class OptionsMarketAssessment:
    """Result of assessing whether DeskRuntime may consume options market data."""

    allowed: bool
    reason_code: str
    reason_detail: str
    data_source: str
    underlying: str
    expiry: str | None
    selected_ce: int
    selected_pe: int
    snapshot_as_of: datetime | None
    snapshot_age_seconds: float | None
    subscription_generation: int
    connection_state: str
    subscriptions_restored: bool
    data_healthy: bool
    ce_fresh: int
    pe_fresh: int
    quote_quality_ok: bool
    health_gate: str
    snapshot: OptionsChainSnapshot | None = None

    def to_status_dict(self) -> dict[str, Any]:
        """Redacted observability payload (no credentials)."""
        return {
            "data_source": self.data_source,
            "underlying": self.underlying,
            "expiry": self.expiry,
            "selected_ce": self.selected_ce,
            "selected_pe": self.selected_pe,
            "snapshot_as_of": None if self.snapshot_as_of is None else self.snapshot_as_of.isoformat(),
            "snapshot_age_seconds": self.snapshot_age_seconds,
            "subscription_generation": self.subscription_generation,
            "connection_state": self.connection_state,
            "subscriptions_restored": self.subscriptions_restored,
            "data_healthy": self.data_healthy,
            "ce_fresh": self.ce_fresh,
            "pe_fresh": self.pe_fresh,
            "quote_quality_ok": self.quote_quality_ok,
            "health_gate": self.health_gate,
            "allowed": self.allowed,
            "reason_code": self.reason_code,
            "reason_detail": self.reason_detail,
        }


def _blocked(
    *,
    reason_code: str,
    detail: str,
    data_source: str = "kite_options",
    underlying: str = "NIFTY",
    expiry: str | None = None,
    selected_ce: int = 0,
    selected_pe: int = 0,
    subscription_generation: int = 0,
    connection_state: str = FEED_DISCONNECTED,
    subscriptions_restored: bool = False,
    data_healthy: bool = False,
    ce_fresh: int = 0,
    pe_fresh: int = 0,
    quote_quality_ok: bool = False,
) -> OptionsMarketAssessment:
    return OptionsMarketAssessment(
        allowed=False,
        reason_code=reason_code,
        reason_detail=detail,
        data_source=data_source,
        underlying=underlying,
        expiry=expiry,
        selected_ce=selected_ce,
        selected_pe=selected_pe,
        snapshot_as_of=None,
        snapshot_age_seconds=None,
        subscription_generation=subscription_generation,
        connection_state=connection_state,
        subscriptions_restored=subscriptions_restored,
        data_healthy=data_healthy,
        ce_fresh=ce_fresh,
        pe_fresh=pe_fresh,
        quote_quality_ok=quote_quality_ok,
        health_gate="BLOCKED",
        snapshot=None,
    )


def assess_live_options_market(
    live_feed: Any | None,
    now: datetime,
    *,
    max_quote_age_seconds: int | None,
) -> OptionsMarketAssessment:
    """Assess whether a live options feed may supply DeskRuntime decision inputs.

    Fail closed on disconnect, reconnecting, unrestored subscriptions, incomplete
    CE/PE freshness, invalid books, stale quotes, generation mismatch, shutdown,
    or missing configuration. Never substitutes an old snapshot.
    """
    if live_feed is None:
        return _blocked(
            reason_code=GATE_FEED_NOT_BOUND,
            detail="live options feed is not bound",
        )
    if max_quote_age_seconds is None:
        return _blocked(
            reason_code=GATE_CONFIG,
            detail="max_quote_age_seconds is not configured",
        )
    if now.tzinfo is None:
        return _blocked(
            reason_code=GATE_CONFIG,
            detail="assessment clock must be timezone-aware",
        )

    selection = getattr(live_feed, "selection", None)
    selected = tuple(getattr(selection, "selected", ()) or ())
    selected_ce = sum(1 for c in selected if getattr(c, "option_type", None) == "CE")
    selected_pe = sum(1 for c in selected if getattr(c, "option_type", None) == "PE")
    expiry = None
    if selected:
        exp = getattr(selected[0], "expiry", None)
        expiry = None if exp is None else str(exp)
    generation = int(getattr(live_feed, "subscription_generation", 0) or 0)
    underlying = getattr(getattr(live_feed, "index", None), "tradingsymbol", None) or "NIFTY"

    if bool(getattr(live_feed, "stopped", False)):
        return _blocked(
            reason_code=GATE_SHUTDOWN,
            detail="options feed shutdown has started; late health revival refused",
            underlying=underlying,
            expiry=expiry,
            selected_ce=selected_ce,
            selected_pe=selected_pe,
            subscription_generation=generation,
        )

    health = live_feed.health(now)
    connection_state = str(health.connection_state)
    ctx = dict(
        underlying=underlying,
        expiry=expiry,
        selected_ce=selected_ce,
        selected_pe=selected_pe,
        subscription_generation=generation,
        connection_state=connection_state,
        subscriptions_restored=bool(health.subscriptions_restored),
        data_healthy=bool(health.data_healthy),
        ce_fresh=int(health.ce_fresh),
        pe_fresh=int(health.pe_fresh),
        quote_quality_ok=int(health.contracts_invalid_book) == 0,
    )

    if health.reconnect_exhausted or connection_state == CONN_EXHAUSTED:
        return _blocked(
            reason_code=GATE_EXHAUSTED,
            detail=health.reason or "reconnect exhausted",
            **ctx,
        )
    if connection_state == CONN_RECONNECTING:
        return _blocked(
            reason_code=GATE_RECONNECTING,
            detail=health.reason or "lifecycle reconnecting",
            **ctx,
        )
    if not health.connected or health.state == FEED_DISCONNECTED:
        return _blocked(
            reason_code=GATE_DISCONNECTED,
            detail=health.reason or "feed disconnected",
            **ctx,
        )
    if not health.subscriptions_restored:
        return _blocked(
            reason_code=GATE_SUBSCRIPTIONS,
            detail="subscriptions not restored for current selection",
            **ctx,
        )
    if selected_ce <= 0 or selected_pe <= 0:
        return _blocked(
            reason_code=GATE_SELECTION,
            detail="selection missing CE and/or PE contracts",
            **ctx,
        )

    coverage = live_feed.contract_freshness(now)
    if any(row.status == CONTRACT_INVALID_BOOK for row in coverage):
        return _blocked(
            reason_code=GATE_INVALID_BOOK,
            detail="one or more selected contracts have invalid or crossed books",
            **ctx,
        )

    # Buffered quotes that fail current-generation freshness are not decision-eligible.
    has_generation_mismatch = any(
        row.status == CONTRACT_MISSING and live_feed.has_buffered_quote(row.instrument_token)
        for row in coverage
    )
    if has_generation_mismatch:
        return _blocked(
            reason_code=GATE_GENERATION,
            detail="quotes present but not from current subscription generation",
            **ctx,
        )
    # Stale (present but aged out) is distinct from missing CE/PE coverage.
    if any(row.status == CONTRACT_STALE for row in coverage):
        return _blocked(
            reason_code=GATE_STALE,
            detail=health.reason or "one or more selected quotes are stale",
            **ctx,
        )
    if int(health.ce_fresh) < selected_ce:
        return _blocked(
            reason_code=GATE_CE_COVERAGE,
            detail=f"fresh CE {health.ce_fresh}/{selected_ce}; full CE window required",
            **ctx,
        )
    if int(health.pe_fresh) < selected_pe:
        return _blocked(
            reason_code=GATE_PE_COVERAGE,
            detail=f"fresh PE {health.pe_fresh}/{selected_pe}; full PE window required",
            **ctx,
        )
    if not health.data_healthy:
        return _blocked(
            reason_code=GATE_DATA_UNHEALTHY,
            detail=health.reason or "data_healthy is false",
            **ctx,
        )

    from src.integrations.kite.nfo_instruments import InstrumentSelectionError
    from src.integrations.kite.options_chain_snapshot import build_options_chain_snapshot

    try:
        snapshot = build_options_chain_snapshot(live_feed, now)
    except InstrumentSelectionError as exc:
        code = getattr(exc, "code", "SNAPSHOT_ERROR")
        return _blocked(
            reason_code=GATE_SNAPSHOT,
            detail=f"{code}: {exc}",
            **ctx,
        )

    if snapshot.as_of is None or snapshot.spot is None or not snapshot.rows:
        return _blocked(
            reason_code=GATE_SNAPSHOT,
            detail="snapshot unavailable after health checks",
            **ctx,
        )

    age = age_seconds(snapshot.as_of, now)
    if age is None or age > max_quote_age_seconds:
        return _blocked(
            reason_code=GATE_STALE,
            detail="snapshot as_of missing, naive, or older than max_quote_age_seconds",
            **ctx,
        )

    return OptionsMarketAssessment(
        allowed=True,
        reason_code=GATE_OK,
        reason_detail="validated fresh CE/PE snapshot",
        data_source="kite_options",
        underlying=underlying,
        expiry=expiry,
        selected_ce=selected_ce,
        selected_pe=selected_pe,
        snapshot_as_of=snapshot.as_of,
        snapshot_age_seconds=age,
        subscription_generation=generation,
        connection_state=connection_state,
        subscriptions_restored=True,
        data_healthy=True,
        ce_fresh=int(health.ce_fresh),
        pe_fresh=int(health.pe_fresh),
        quote_quality_ok=True,
        health_gate="PASS",
        snapshot=snapshot,
    )
