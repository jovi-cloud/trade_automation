"""NIFTY options opportunity engine: candidate evaluation, deterministic ranking, and
hand-off to the deterministic option sizing module.

Selection never prefers a contract only because it is cheap or far out of the money.
Missing data is reported as unavailable (None), never as zero.
Engine thresholds are selection filters for owner review. They are not risk limits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Sequence

from src.operational_risk import option_sizing as sz
from src.options_engine.underlying import (
    BIAS_BEARISH,
    BIAS_BULLISH,
    QUALITY_OK,
    UnderlyingContext,
)
from src.risk.config import TradeCosts

OPTION_FOR_BIAS = {BIAS_BULLISH: "CE", BIAS_BEARISH: "PE"}

# Rejection codes specific to the engine (quote and contract codes come from option_sizing).
UNDERLYING_NOT_USABLE = "UNDERLYING_NOT_USABLE"
DIRECTION_NOT_SUPPORTED = "DIRECTION_NOT_SUPPORTED"
OPTION_TYPE_MISMATCH = "OPTION_TYPE_MISMATCH"
EXPIRY_OUT_OF_WINDOW = "EXPIRY_OUT_OF_WINDOW"
STRIKE_TOO_FAR_OTM = "STRIKE_TOO_FAR_OTM"
UNIDENTIFIED_CONTRACT = "UNIDENTIFIED_CONTRACT"

# Ranking weights (fixed, documented). Unavailable components are dropped and the
# remaining weights are renormalised, so unavailable data never scores as zero.
WEIGHTS = {
    "spread": Decimal("0.35"),
    "liquidity": Decimal("0.25"),
    "open_interest": Decimal("0.15"),
    "moneyness": Decimal("0.15"),
    "freshness": Decimal("0.10"),
}


@dataclass(frozen=True)
class EngineConfig:
    min_days_to_expiry: int = 1
    max_days_to_expiry: int = 45
    max_moneyness_pct: Decimal = Decimal("3.0")
    max_spread_pct: Decimal = Decimal("2.0")
    min_volume: int = 100
    max_quote_age_seconds: int = 10
    max_metadata_age_days: int = 7

    def __post_init__(self) -> None:
        if self.min_days_to_expiry < 0 or self.max_days_to_expiry < self.min_days_to_expiry:
            raise ValueError("invalid expiry window")
        if self.max_moneyness_pct <= 0 or self.max_spread_pct <= 0:
            raise ValueError("moneyness and spread bounds must be positive")


@dataclass(frozen=True)
class ChainRow:
    """One option chain row as supplied by a feed (contract metadata and quote may be missing)."""

    contract: sz.ContractMetadata | None
    quote: sz.OptionQuote | None
    open_interest: int | None = None


@dataclass(frozen=True)
class CandidateEvaluation:
    status: str  # CANDIDATE or REJECTED
    symbol: str | None
    option_type: str | None
    expiry: date | None
    strike: Decimal | None
    premium_mid: Decimal | None
    bid: Decimal | None
    ask: Decimal | None
    quote_time: datetime | None
    spread_pct: Decimal | None
    volume: int | None
    open_interest: int | None
    moneyness_pct: Decimal | None
    days_to_expiry: int | None
    components: dict[str, Decimal | None] = field(default_factory=dict)
    score: Decimal | None = None
    rank: int | None = None
    selected: bool = False
    rationale: tuple[str, ...] = ()
    rejection_code: str | None = None
    rejection_detail: str | None = None
    contract: sz.ContractMetadata | None = None
    quote: sz.OptionQuote | None = None


@dataclass(frozen=True)
class OpportunityReport:
    underlying: UnderlyingContext
    required_option_type: str | None
    candidates: tuple[CandidateEvaluation, ...]
    rejected: tuple[CandidateEvaluation, ...]
    selected: CandidateEvaluation | None
    summary: str


def _reject(base: dict[str, Any], code: str, detail: str) -> CandidateEvaluation:
    return CandidateEvaluation(status="REJECTED", rejection_code=code, rejection_detail=detail, **base)


def _base(row: ChainRow, now: datetime, spot: Decimal | None) -> dict[str, Any]:
    c, q = row.contract, row.quote
    mid = None
    spread = None
    if q is not None and q.bid > 0 and q.ask > 0 and q.ask >= q.bid:
        mid = (q.bid + q.ask) / 2
        spread = ((q.ask - q.bid) / mid * 100).quantize(Decimal("0.01"))
    moneyness = None
    if c is not None and spot is not None and spot > 0:
        moneyness = ((c.strike - spot) / spot * 100).quantize(Decimal("0.01"))
    dte = (c.expiry - now.date()).days if c is not None else None
    return dict(
        symbol=c.symbol if c else (q.symbol if q else None),
        option_type=c.option_type if c else None,
        expiry=c.expiry if c else None,
        strike=c.strike if c else None,
        premium_mid=mid.quantize(Decimal("0.01")) if mid is not None else None,
        bid=q.bid if q else None,
        ask=q.ask if q else None,
        quote_time=q.quote_time if q else None,
        spread_pct=spread,
        volume=q.volume if q else None,
        # Row-level OI wins; otherwise the quote's own OI (previously dropped silently).
        open_interest=row.open_interest if row.open_interest is not None else (q.open_interest if q else None),
        moneyness_pct=moneyness,
        days_to_expiry=dte,
        contract=c,
        quote=q,
    )


def _normalise(values: dict[str, Decimal | None], higher_is_better: bool) -> dict[str, Decimal | None]:
    present = [v for v in values.values() if v is not None]
    if not present:
        return {k: None for k in values}
    top = max(present)
    out: dict[str, Decimal | None] = {}
    for k, v in values.items():
        if v is None:
            out[k] = None
        elif top == 0:
            out[k] = Decimal("0") if higher_is_better else Decimal("1")
        else:
            ratio = v / top
            out[k] = ratio if higher_is_better else Decimal("1") - ratio
    return out


def evaluate_chain(
    rows: Sequence[ChainRow],
    underlying: UnderlyingContext,
    *,
    spot: Decimal | None,
    now: datetime,
    config: EngineConfig = EngineConfig(),
) -> OpportunityReport:
    """Evaluate option rows against the underlying bias and rank the survivors deterministically."""
    required = OPTION_FOR_BIAS.get(underlying.bias)
    usable = underlying.quality == QUALITY_OK
    if not usable:
        required = None
    if usable and required is None:
        reason = f"underlying bias {underlying.bias} does not support a CE or PE opportunity"
    elif not usable:
        reason = "underlying context is not usable: " + "; ".join(underlying.reasons)
    else:
        reason = None

    rejected: list[CandidateEvaluation] = []
    survivors: list[tuple[CandidateEvaluation, ChainRow]] = []

    for row in rows:
        base = _base(row, now, spot)
        if row.contract is None and row.quote is None:
            rejected.append(_reject(base, sz.CONTRACT_METADATA_MISSING, "Row has neither contract metadata nor quote"))
            continue
        if row.contract is None:
            rejected.append(_reject(base, UNIDENTIFIED_CONTRACT, "Quote has no contract metadata; strike and expiry unknown"))
            continue
        if reason is not None:
            code = UNDERLYING_NOT_USABLE if not usable else DIRECTION_NOT_SUPPORTED
            rejected.append(_reject(base, code, reason))
            continue

        ok, code, detail = sz.validate_contract(
            row.contract, now=now, max_metadata_age_days=config.max_metadata_age_days
        )
        if not ok:
            rejected.append(_reject(base, code, detail))
            continue
        if row.contract.option_type != required:
            rejected.append(_reject(base, OPTION_TYPE_MISMATCH, f"Bias needs {required}, contract is {row.contract.option_type}"))
            continue
        dte = base["days_to_expiry"]
        if dte < config.min_days_to_expiry or dte > config.max_days_to_expiry:
            rejected.append(_reject(base, EXPIRY_OUT_OF_WINDOW, f"{dte} days to expiry outside {config.min_days_to_expiry}-{config.max_days_to_expiry}"))
            continue
        if base["moneyness_pct"] is None:
            rejected.append(_reject(base, UNDERLYING_NOT_USABLE, "Spot unavailable; moneyness cannot be measured"))
            continue
        signed = base["moneyness_pct"] if required == "CE" else -base["moneyness_pct"]
        # Positive signed value = out of the money for the required side.
        if signed > config.max_moneyness_pct:
            rejected.append(_reject(base, STRIKE_TOO_FAR_OTM, f"{signed}% out of the money exceeds {config.max_moneyness_pct}%"))
            continue
        ok, code, detail = sz.validate_quote(
            row.quote,
            now=now,
            max_quote_age_seconds=config.max_quote_age_seconds,
            max_spread_pct=config.max_spread_pct,
            min_volume=config.min_volume,
        )
        if not ok:
            rejected.append(_reject(base, code, detail))
            continue
        survivors.append((CandidateEvaluation(status="CANDIDATE", **base, rationale=()), row))

    candidates = _rank(survivors, now, config)
    selected = candidates[0] if candidates else None
    if selected is not None:
        candidates[0] = _with(selected, selected=True)
        selected = candidates[0]
    summary = (
        f"Selected {selected.symbol}" if selected else
        ("No suitable candidate" if reason is None else reason)
    )
    return OpportunityReport(
        underlying=underlying,
        required_option_type=required,
        candidates=tuple(candidates),
        rejected=tuple(rejected),
        selected=selected,
        summary=summary,
    )


def _with(c: CandidateEvaluation, **changes: Any) -> CandidateEvaluation:
    data = {f: getattr(c, f) for f in c.__dataclass_fields__}
    data.update(changes)
    return CandidateEvaluation(**data)


def _rank(
    survivors: list[tuple[CandidateEvaluation, ChainRow]],
    now: datetime,
    config: EngineConfig,
) -> list[CandidateEvaluation]:
    if not survivors:
        return []
    spread = {c.symbol: c.spread_pct for c, _ in survivors}
    volume = {c.symbol: Decimal(c.volume) if c.volume is not None else None for c, _ in survivors}
    oi = {c.symbol: Decimal(c.open_interest) if c.open_interest is not None else None for c, _ in survivors}
    money = {c.symbol: abs(c.moneyness_pct) / config.max_moneyness_pct * 100 for c, _ in survivors}
    fresh = {
        c.symbol: (Decimal(config.max_quote_age_seconds) - Decimal((now - c.quote_time).total_seconds())) / Decimal(config.max_quote_age_seconds) * 100
        for c, _ in survivors
    }
    spread_score = {k: (None if v is None else Decimal("1") - min(v / config.max_spread_pct, Decimal("1"))) for k, v in spread.items()}
    liq = _normalise(volume, higher_is_better=True)
    oi_score = _normalise(oi, higher_is_better=True)
    money_score = {k: Decimal("1") - min(v / Decimal("100"), Decimal("1")) for k, v in money.items()}
    fresh_score = {k: max(min(v / Decimal("100"), Decimal("1")), Decimal("0")) for k, v in fresh.items()}

    scored: list[CandidateEvaluation] = []
    for c, _row in survivors:
        comps = {
            "spread": spread_score[c.symbol],
            "liquidity": liq[c.symbol],
            "open_interest": oi_score[c.symbol],
            "moneyness": money_score[c.symbol],
            "freshness": fresh_score[c.symbol],
        }
        avail = {k: v for k, v in comps.items() if v is not None}
        total_w = sum((WEIGHTS[k] for k in avail), Decimal("0"))
        score = (sum((WEIGHTS[k] * v for k, v in avail.items()), Decimal("0")) / total_w).quantize(Decimal("0.0001"))
        rationale = [
            f"spread {c.spread_pct}% -> {_fmt(comps['spread'])}",
            f"volume {c.volume} -> {_fmt(comps['liquidity'])}",
            f"open interest {c.open_interest if c.open_interest is not None else 'UNAVAILABLE'} -> {_fmt(comps['open_interest'])}",
            f"moneyness {c.moneyness_pct}% -> {_fmt(comps['moneyness'])}",
            f"quote age {(now - c.quote_time).total_seconds():.0f}s -> {_fmt(comps['freshness'])}",
        ]
        if comps["open_interest"] is None:
            rationale.append("open interest unavailable: weight redistributed, not scored as zero")
        scored.append(_with(c, components=comps, score=score, rationale=tuple(rationale)))

    scored.sort(key=lambda c: (-c.score, c.symbol or ""))
    ranked = []
    for i, c in enumerate(scored, start=1):
        ranked.append(_with(c, rank=i))
    return ranked


def _fmt(v: Decimal | None) -> str:
    return "UNAVAILABLE" if v is None else str(v.quantize(Decimal("0.0001")))


@dataclass(frozen=True)
class IntegrationResult:
    status: str  # SIZED, REJECTED or BLOCKED
    reason_code: str
    detail: str
    candidate_symbol: str | None
    decision: sz.SizingDecision | None = None


BLOCKING_SIZING_CODES = frozenset({sz.RISK_RANGE_NOT_APPROVED})


def size_selected(
    candidate: CandidateEvaluation,
    *,
    stop_premium: Any,
    now: datetime,
    settings: sz.RiskSettings | None,
    bounds: sz.RiskSettingBounds | None,
    cost_per_lot: TradeCosts | None,
    trades_today: int,
    open_positions: int,
    daily_realized_loss: Decimal,
    open_exposure: Decimal,
) -> IntegrationResult:
    """Pass a ranked candidate to the deterministic sizing module. Never bypasses it.

    Missing approved settings or cost inputs return BLOCKED, so the engine can
    keep evaluating while sizing is unavailable.
    """
    if candidate.status != "CANDIDATE" or candidate.contract is None or candidate.quote is None:
        return IntegrationResult("REJECTED", "NO_CANDIDATE", "No candidate to size", None)
    if settings is None or bounds is None:
        return IntegrationResult("BLOCKED", sz.RISK_RANGE_NOT_APPROVED, "Approved risk settings unavailable", candidate.symbol)
    if cost_per_lot is None:
        return IntegrationResult("BLOCKED", sz.INVALID_INPUT, "Explicit cost inputs unavailable", candidate.symbol)
    decision = sz.size_option_trade(
        candidate_id=f"{candidate.symbol}@{candidate.quote.quote_time.isoformat()}",
        contract=candidate.contract,
        quote=candidate.quote,
        entry_premium=candidate.premium_mid,
        stop_premium=stop_premium,
        settings=settings,
        bounds=bounds,
        cost_per_lot=cost_per_lot,
        now=now,
        trades_today=trades_today,
        open_positions=open_positions,
        daily_realized_loss=daily_realized_loss,
        open_exposure=open_exposure,
    )
    if decision.approved:
        return IntegrationResult("SIZED", decision.reason_code, decision.reason_detail, candidate.symbol, decision)
    status = "BLOCKED" if decision.reason_code in BLOCKING_SIZING_CODES else "REJECTED"
    return IntegrationResult(status, decision.reason_code, decision.reason_detail, candidate.symbol, decision)
