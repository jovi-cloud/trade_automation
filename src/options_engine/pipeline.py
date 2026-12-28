"""Traceable NIFTY options workflow:
intelligence → options engine → candidate trace → manual stop → deterministic sizing →
risk admission → options paper execution (src.options_paper) → candidate record.

Nothing here places a broker order. By default, admissions call OptionsPaperService.admit
directly. When ``execution_route`` is supplied (R1.2), admissions go through
OrderAuthorisation → ExecutionGateway → ExecutionPort instead — with no silent fallback.

The lifecycle (entries, marks, exits, journal, reports) lives in src.options_paper.service;
this module connects the stages and records every outcome.

All settings, costs, stops and option metadata passed in tests are SYNTHETIC_TEST values.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Sequence

from src.execution.integration import (
    OUTCOME_ADMITTED,
    OUTCOME_DUPLICATE,
    PipelineExecutionRoute,
    admit_via_execution_gateway,
)
from src.market_data.models import MarketBar
from src.operational_risk import option_sizing as sz
from src.options_engine import engine as eng
from src.options_engine import underlying as und
from src.options_paper.service import (
    ManualStop,
    OptionsPaperService,
    TargetInput,
    validate_stop,
)
from src.risk.config import TradeCosts

# Outcome states
STATUS_NO_DIRECTIONAL = "NO_DIRECTIONAL_TRADE"
STATUS_REJECTED = "REJECTED"
STATUS_BLOCKED = "BLOCKED"
STATUS_ADMITTED = "ADMITTED"
STATUS_DUPLICATE = "DUPLICATE"
STATUS_CLOSED = "CLOSED"

NO_SUITABLE_CANDIDATE = "NO_SUITABLE_CANDIDATE"
DUPLICATE_CANDIDATE = "DUPLICATE_CANDIDATE"

# Compatibility names used by existing tests
STOP_MISSING = "STOP_PREMIUM_MISSING"
STOP_SOURCE_MISSING = "STOP_SOURCE_MISSING"
StopInput = ManualStop


@dataclass(frozen=True)
class CandidateTrace:
    trace_id: str
    underlying_last_close: Decimal | None
    underlying_as_of: datetime | None
    bias: str
    sentiment_regime: str | None
    chain_size: int
    ranked: tuple[str, ...]
    rejected: tuple[tuple[str, str], ...]
    selected_symbol: str | None
    quote_time: datetime | None
    stop_premium: Decimal | None
    stop_source: str | None
    sizing_status: str | None
    sizing_reason: str | None
    lots: int
    quantity: int
    worst_case_loss: Decimal | None
    status: str
    reason_code: str | None
    reason_detail: str | None
    paper_trade_id: str | None = None


def make_trace_id(parts: Sequence[Any]) -> str:
    """Deterministic identifier: identical inputs always give the same trace id."""
    canonical = json.dumps([str(p) for p in parts], separators=(",", ":"))
    return "OPT-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]


def _record(ledger: OptionsPaperService, trace: CandidateTrace) -> CandidateTrace:
    ledger.record_candidate(trace.trace_id, {
        "status": trace.status,
        "reason_code": trace.reason_code,
        "reason_detail": trace.reason_detail,
        "selected_symbol": trace.selected_symbol,
        "bias": trace.bias,
        "paper_trade_id": trace.paper_trade_id,
        "sizing_reason": trace.sizing_reason,
        "rejected": [list(r) for r in trace.rejected],
    })
    return trace


def run_workflow(
    *,
    bars: Sequence[MarketBar],
    chain: Sequence[eng.ChainRow],
    spot: Decimal | None,
    now: datetime,
    ledger: OptionsPaperService,
    stop: ManualStop,
    target: TargetInput | None,
    max_stop_age_seconds: int | None,
    settings: sz.RiskSettings | None,
    bounds: sz.RiskSettingBounds | None,
    cost_per_lot: TradeCosts | None,
    sentiment_regime: str | None = None,
    underlying_config: und.UnderlyingConfig = und.UnderlyingConfig(),
    engine_config: eng.EngineConfig = eng.EngineConfig(),
    risk_profile_id: str | None = None,
    risk_profile_approved_at: str | None = None,
    execution_route: PipelineExecutionRoute | None = None,
) -> CandidateTrace:
    """One pass of the workflow. Every outcome is recorded; only an admitted candidate creates a position.

    ``execution_route=None`` (default): direct PAPER admit — unchanged legacy path.
    ``execution_route`` set: gateway-mediated admit; never falls back to direct admit.
    """
    ctx = und.assess_underlying(bars, underlying_config, sentiment_regime=sentiment_regime)
    report = eng.evaluate_chain(chain, ctx, spot=spot, now=now, config=engine_config)
    selected = report.selected
    quote_time = selected.quote_time if selected else None
    trace_id = make_trace_id([
        ctx.bias, ctx.last_close, sentiment_regime,
        selected.symbol if selected else "NONE",
        quote_time.isoformat() if quote_time else "NONE",
        stop.stop_premium, stop.source, stop.set_at, stop.contract_symbol,
    ])
    base = dict(
        trace_id=trace_id,
        underlying_last_close=ctx.last_close,
        underlying_as_of=ctx.as_of,
        bias=ctx.bias,
        sentiment_regime=sentiment_regime,
        chain_size=len(chain),
        ranked=tuple(c.symbol for c in report.candidates),
        rejected=tuple((c.symbol or "UNIDENTIFIED", c.rejection_code or "") for c in report.rejected),
        selected_symbol=selected.symbol if selected else None,
        quote_time=quote_time,
        stop_premium=None,
        stop_source=stop.source,
        sizing_status=None,
        sizing_reason=None,
        lots=0,
        quantity=0,
        worst_case_loss=None,
        status=STATUS_NO_DIRECTIONAL,
        reason_code=None,
        reason_detail=report.summary,
    )

    if selected is None:
        if ctx.bias in (und.BIAS_BULLISH, und.BIAS_BEARISH) and ctx.quality == und.QUALITY_OK:
            return _record(ledger, CandidateTrace(**{**base, "status": STATUS_REJECTED,
                                                     "reason_code": NO_SUITABLE_CANDIDATE}))
        if ctx.quality != und.QUALITY_OK:
            return _record(ledger, CandidateTrace(**{**base, "status": STATUS_REJECTED,
                                                     "reason_code": eng.UNDERLYING_NOT_USABLE}))
        return _record(ledger, CandidateTrace(**{**base, "status": STATUS_NO_DIRECTIONAL, "reason_code": None}))

    if trace_id in ledger.seen:
        return _record(ledger, CandidateTrace(**{**base, "status": STATUS_DUPLICATE,
                                                 "reason_code": DUPLICATE_CANDIDATE,
                                                 "reason_detail": "Trace id already produced a paper trade"}))

    entry = selected.premium_mid
    ok, code, detail = validate_stop(
        stop, contract_symbol=selected.symbol, entry_premium=entry, now=now, max_age_seconds=max_stop_age_seconds,
    )
    if not ok:
        return _record(ledger, CandidateTrace(**{**base, "status": STATUS_BLOCKED,
                                                 "reason_code": code, "reason_detail": detail}))
    base["stop_premium"] = stop.stop_premium

    day = now.date().isoformat()
    res = eng.size_selected(
        selected,
        stop_premium=stop.stop_premium,
        now=now,
        settings=settings,
        bounds=bounds,
        cost_per_lot=cost_per_lot,
        trades_today=ledger.trades_today(day),
        open_positions=0 if ledger.open is None else 1,
        daily_realized_loss=ledger.daily_loss(day),
        open_exposure=Decimal("0"),  # one-position limit already covers open exposure
    )
    d = res.decision
    base.update(sizing_status=res.status, sizing_reason=res.reason_code,
                lots=d.lots if d else 0, quantity=d.quantity if d else 0,
                worst_case_loss=d.worst_case_total_loss if d else None)
    if res.status != "SIZED":
        status = STATUS_BLOCKED if res.status == "BLOCKED" else STATUS_REJECTED
        return _record(ledger, CandidateTrace(**{**base, "status": status, "reason_code": res.reason_code,
                                                 "reason_detail": res.detail}))

    risk_snapshot = None
    if settings is not None and bounds is not None and cost_per_lot is not None and d is not None:
        from src.desk_ops.risk_profile import build_admission_risk_snapshot

        risk_snapshot = build_admission_risk_snapshot(
            settings=settings,
            bounds=bounds,
            cost_per_lot=cost_per_lot,
            decision=d,
            risk_profile_id=risk_profile_id,
            risk_profile_approved_at=risk_profile_approved_at,
        )

    # --- R1.2 optional gateway route (explicit; default remains direct PAPER admit) ---
    if execution_route is not None:
        if risk_snapshot is None or cost_per_lot is None or d is None:
            return _record(
                ledger,
                CandidateTrace(
                    **{
                        **base,
                        "status": STATUS_BLOCKED,
                        "reason_code": "RISK_SNAPSHOT_REQUIRED",
                        "reason_detail": "Gateway route refused: incomplete risk snapshot or costs",
                    }
                ),
            )
        admit_entry = getattr(execution_route, "admit_entry", None)
        if callable(admit_entry):
            result = admit_entry(
                trace_id=trace_id,
                decision=d,
                risk_snapshot=risk_snapshot,
                selected=selected,
                stop=stop,
                target=target,
                cost_per_lot=cost_per_lot,
                max_stop_age_seconds=max_stop_age_seconds,
                now=now,
                paper_ledger=ledger,
                underlying_as_of=ctx.as_of,
                underlying_price=ctx.last_close,
            )
        else:
            result = admit_via_execution_gateway(
                execution_route,
                trace_id=trace_id,
                decision=d,
                risk_snapshot=risk_snapshot,
                selected_symbol=selected.symbol,
                option_type=selected.option_type,
                stop=stop,
                target=target,
                cost_per_lot=cost_per_lot,
                max_stop_age_seconds=max_stop_age_seconds,
                now=now,
                paper_ledger=ledger,
            )
        if result.outcome == OUTCOME_ADMITTED:
            detail = result.reason_detail or "Admitted via ExecutionGateway"
            return _record(
                ledger,
                CandidateTrace(
                    **{
                        **base,
                        "status": STATUS_ADMITTED,
                        "reason_code": result.reason_code,
                        "reason_detail": detail,
                        "paper_trade_id": result.trade_id,
                        "lots": d.lots,
                        "quantity": result.filled_qty or d.quantity,
                    }
                ),
            )
        if result.outcome == OUTCOME_DUPLICATE:
            return _record(
                ledger,
                CandidateTrace(
                    **{
                        **base,
                        "status": STATUS_DUPLICATE,
                        "reason_code": DUPLICATE_CANDIDATE,
                        "reason_detail": result.reason_detail or "Duplicate candidate",
                        "paper_trade_id": result.trade_id,
                    }
                ),
            )
        return _record(
            ledger,
            CandidateTrace(
                **{
                    **base,
                    "status": STATUS_BLOCKED,
                    "reason_code": result.reason_code,
                    "reason_detail": result.reason_detail or "Gateway admission refused",
                    "quantity": result.filled_qty if result.filled_qty else base["quantity"],
                }
            ),
        )

    # --- Default: direct PAPER admit (unchanged) ---
    admitted, reason, trade_id = ledger.admit(
        trace_id,
        d,
        entry_time=now,
        stop=stop,
        target=target,
        cost_per_lot=cost_per_lot,
        option_type=selected.option_type,
        max_stop_age_seconds=max_stop_age_seconds,
        risk_snapshot=risk_snapshot,
    )
    if admitted:
        return _record(ledger, CandidateTrace(**{**base, "status": STATUS_ADMITTED, "reason_code": reason,
                                                 "reason_detail": "Admitted to options paper ledger",
                                                 "paper_trade_id": trade_id}))
    status = STATUS_DUPLICATE if reason == DUPLICATE_CANDIDATE else STATUS_BLOCKED
    return _record(ledger, CandidateTrace(**{**base, "status": status, "reason_code": reason,
                                             "reason_detail": "Admission refused"}))


def summarise(traces: Sequence[CandidateTrace], ledger: OptionsPaperService | None = None) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for t in traces:
        counts[t.status] = counts.get(t.status, 0) + 1
    closed = ledger.closed if ledger is not None else []
    pnl = sum((c["net_pnl"] for c in closed), Decimal("0")) if closed else None
    return {"counts": counts, "closed_trades": len(closed), "net_pnl": pnl}
