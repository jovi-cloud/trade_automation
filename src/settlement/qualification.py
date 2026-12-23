"""F1-D/E: separate provisional opportunity analysis from final paper qualification.

The engine's deterministic decision on the stored (raw) candles is the provisional analysis and is shown
immediately. A QUALIFIED engine decision becomes a QUALIFIED paper candidate only when:
  - every required input candle resolves to its accepted canonical version (SETTLED, version present,
    version equal to the settled value), with no gaps, inside an aligned window that is not stale;
  - the same engine, re-run on those canonical candles, reaches the same QUALIFIED decision and setup
    (when no canonical re-evaluation is available, any raw/canonical difference blocks: VALUE_MISMATCH);
  - historical evidence is validated where the strategy depends on it, and risk is approved.
A QUALIFIED setup is never an order and never starts a paper session.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Protocol, Sequence
from zoneinfo import ZoneInfo

from src.settlement.canonical import canonical_bars
from src.settlement.lifecycle import STATE_SETTLED

IST = ZoneInfo("Asia/Kolkata")

OUTCOME_POTENTIAL = "POTENTIAL"
OUTCOME_WAIT = "WAIT"
OUTCOME_QUALIFIED = "QUALIFIED"
OUTCOME_NO_OPPORTUNITY = "NO_OPPORTUNITY"

DIRECTIONAL_SETUPS = ("BULLISH_MOMENTUM_SETUP", "BEARISH_MOMENTUM_SETUP")
# Matches the candle windows read by nifty_intelligence.evaluate_live_nifty_intelligence.
REQUIRED_INPUTS: tuple[tuple[str, int], ...] = (("1m", 60), ("5m", 60))
# The 1m window ends at the last minute inside the engine's 5m anchor candle, so both windows end at the
# same instant (the anchor's close) and the newest, still-provisional minutes are not inputs.
ONE_MINUTE_OFFSET_IN_5M = timedelta(minutes=4)
# Same limit as the engine's 5m freshness (ops_bars_reader.FRESHNESS_THRESHOLDS_SECONDS["5m"]).
INPUT_STALE_AFTER_SECONDS = 420.0
VALUE_MISMATCH = "VALUE_MISMATCH"

TARGET_UNAVAILABLE = "UNAVAILABLE (no owner-approved reward/risk parameter)"
SIZING_NOT_APPLICABLE = "NOT APPLICABLE (index only; NFO deferred)"


class PaperQualificationError(RuntimeError):
    pass


class SettlementInputProvider(Protocol):
    def assess_inputs(self, timeframe: str, anchor: datetime, count: int) -> Sequence[Any] | None:
        """Canonical statuses (objects with `state`, optionally `canonical`/`raw`) for the `count` stored
        candles ending at `anchor`, or None when unavailable. Anything other than SETTLED blocks."""


# (canonical 1m bars, canonical 5m bars) -> (engine decision, intelligence report)
CanonicalEvaluator = Callable[[tuple, tuple], tuple[Any, Any]]


class UnavailableSettlementProvider:
    """Used when no settlement store is configured or migration 012 is not applied."""

    detail = "settlement verification not deployed (migration 012 pending)"

    def assess_inputs(self, timeframe: str, anchor: datetime, count: int) -> None:
        return None

    def bar_settlement(self, timeframe: str, start: datetime, end: datetime) -> None:
        return None

    def bar_states(self, timeframe: str, start: datetime, end: datetime) -> None:
        return None

    def stamp(self) -> None:
        return None


@dataclass(frozen=True)
class InputSettlement:
    timeframe: str
    anchor: str
    required: int
    assessed: int
    settled: int
    states: tuple[tuple[str, int], ...]
    available: bool
    detail: str = ""
    corrected: int = 0
    statuses: tuple = field(default=(), compare=False, repr=False)

    @property
    def complete(self) -> bool:
        return (self.available and self.settled >= self.required and self.assessed == self.settled)

    def summary(self) -> str:
        if not self.available:
            return f"{self.timeframe}: {self.detail or 'settlement status unavailable'}"
        states = ", ".join(f"{s}={n}" for s, n in self.states) or "none"
        text = f"{self.timeframe}: settled {self.settled}/{self.required} ({states})"
        if self.corrected:
            text += f"; {self.corrected} stored candle(s) differ from their canonical version"
        if self.detail:
            text += f" [{self.detail}]"
        return text


@dataclass(frozen=True)
class HistoricalEvidence:
    required: bool = False
    validated: bool | None = None
    detail: str = "strategy does not depend on historical evidence"
    # Display/diagnostic context from the historical evidence provider; never affects the outcome.
    context: Any = field(default=None, compare=False)

    def context_payload(self) -> dict[str, Any]:
        if isinstance(self.context, dict):
            return dict(self.context)
        return {"gate": "NOT_CONFIGURED", "status": "UNAVAILABLE", "label": "UNAVAILABLE", "summary": self.detail,
                "influences_qualification": bool(self.required), "evidence": []}


@dataclass(frozen=True)
class ProvisionalPlan:
    direction: str
    entry: str
    stop: str
    risk_points: str
    target: str = TARGET_UNAVAILABLE
    sizing: str = SIZING_NOT_APPLICABLE
    label: str = "PROVISIONAL"


@dataclass(frozen=True)
class CanonicalCheck:
    """The engine's own decision re-evaluated on the canonical input versions."""

    final_decision: str
    setup: str
    risk_status: str
    candle_timestamp_5m: str
    corrected_inputs: int
    agrees: bool


@dataclass(frozen=True)
class QualificationResult:
    outcome: str
    engine_decision: str
    reasons: tuple[str, ...]
    inputs: tuple[InputSettlement, ...]
    evidence: HistoricalEvidence
    plan: ProvisionalPlan | None
    canonical: CanonicalCheck | None = None
    executable: bool = field(default=False, init=False)

    @property
    def paper_eligible(self) -> bool:
        return self.outcome == OUTCOME_QUALIFIED

    def to_payload(self) -> dict[str, Any]:
        c = self.canonical
        return {
            "outcome": self.outcome,
            "engine_decision": self.engine_decision,
            "reasons": list(self.reasons),
            "inputs": [i.summary() for i in self.inputs],
            "evidence": self.evidence.detail,
            "historical_context": self.evidence.context_payload(),
            "plan": None if self.plan is None else {
                "label": self.plan.label, "direction": self.plan.direction, "entry": self.plan.entry,
                "stop": self.plan.stop, "risk_points": self.plan.risk_points, "target": self.plan.target,
                "sizing": self.plan.sizing,
            },
            "canonical": None if c is None else {
                "final_decision": c.final_decision, "setup": c.setup, "risk_status": c.risk_status,
                "candle_timestamp_5m": c.candle_timestamp_5m, "corrected_inputs": c.corrected_inputs,
                "agrees": c.agrees,
            },
            "executable": False,
        }


def _dec(raw: Any) -> Decimal | None:
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError, TypeError):
        return None


def provisional_plan(decision: Any, intel: Any, *, label: str = "PROVISIONAL") -> ProvisionalPlan | None:
    """Entry at the last close; stop at the engine's own invalidation level. No target is invented."""
    setup = getattr(decision, "setup_classification", "")
    if setup not in DIRECTIONAL_SETUPS or intel is None:
        return None
    entry = _dec(getattr(intel, "last_close", None))
    bullish = setup == "BULLISH_MOMENTUM_SETUP"
    stop = _dec(getattr(intel, "support" if bullish else "resistance", None))
    if entry is None or stop is None:
        return None
    risk = (entry - stop) if bullish else (stop - entry)
    if risk <= 0:
        return None
    return ProvisionalPlan(
        direction="LONG" if bullish else "SHORT",
        entry=str(entry),
        stop=str(stop),
        risk_points=str(risk),
        label=label,
    )


def _parse_anchor(raw: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None
    return dt.astimezone(IST) if dt.tzinfo is not None else None


def input_anchors(decision: Any) -> dict[str, datetime | None]:
    """Aligned window ends: the engine's 5m anchor and the last 1m candle inside it."""
    a5 = _parse_anchor(getattr(decision, "candle_timestamp_5m", None))
    return {"5m": a5, "1m": a5 + ONE_MINUTE_OFFSET_IN_5M if a5 is not None else None}


def gather_inputs(decision: Any, provider: SettlementInputProvider) -> tuple[InputSettlement, ...]:
    anchors = input_anchors(decision)
    out = []
    for tf, count in REQUIRED_INPUTS:
        anchor = anchors[tf]
        if anchor is None:
            raw_anchor = getattr(decision, "candle_timestamp_5m", None)
            out.append(InputSettlement(tf, str(raw_anchor), count, 0, 0, (), False, "no 5m input candle timestamp"))
            continue
        assessed = provider.assess_inputs(tf, anchor, count)
        detail = str(getattr(provider, "detail", "") or "")
        if assessed is None:
            out.append(InputSettlement(tf, anchor.isoformat(), count, 0, 0, (), False,
                                       detail or "settlement status unavailable"))
            continue
        tally: dict[str, int] = {}
        eligible = corrected = 0
        for a in assessed:
            tally[a.state] = tally.get(a.state, 0) + 1
            if a.state == STATE_SETTLED and getattr(a, "canonical", True) is not None:
                eligible += 1
                if getattr(a, "raw_matches", True) is False:
                    corrected += 1
        out.append(InputSettlement(
            tf, anchor.isoformat(), count, len(assessed), eligible, tuple(sorted(tally.items())), True,
            detail, corrected, tuple(assessed),
        ))
    return tuple(out)


def _canonical_check(
    decision: Any,
    inputs: Sequence[InputSettlement],
    provider: Any,
    evaluator: CanonicalEvaluator,
) -> tuple[CanonicalCheck, Any, Any]:
    symbol = str(getattr(provider, "symbol", "NIFTY"))
    exchange = str(getattr(provider, "exchange", "NSE"))
    windows = {i.timeframe: canonical_bars(i.statuses, symbol=symbol, exchange=exchange, timeframe=i.timeframe)
               for i in inputs}
    cdec, cintel = evaluator(windows["1m"], windows["5m"])
    setup = str(getattr(decision, "setup_classification", ""))
    c_setup = str(getattr(cdec, "setup_classification", ""))
    c_anchor = _parse_anchor(getattr(cdec, "candle_timestamp_5m", None))
    agrees = (
        str(getattr(cdec, "final_decision", "")) == OUTCOME_QUALIFIED
        and c_setup == setup
        and str(getattr(cdec, "risk_status", "")) == "APPROVED"
        and c_anchor is not None and c_anchor == input_anchors(decision)["5m"]
    )
    check = CanonicalCheck(
        final_decision=str(getattr(cdec, "final_decision", "")),
        setup=c_setup,
        risk_status=str(getattr(cdec, "risk_status", "")),
        candle_timestamp_5m=str(getattr(cdec, "candle_timestamp_5m", "")),
        corrected_inputs=sum(i.corrected for i in inputs),
        agrees=agrees,
    )
    return check, cdec, cintel


def qualify_decision(
    decision: Any,
    *,
    provider: SettlementInputProvider,
    evidence: HistoricalEvidence = HistoricalEvidence(),
    plan: ProvisionalPlan | None = None,
    canonical_evaluator: CanonicalEvaluator | None = None,
    now: datetime | None = None,
) -> QualificationResult:
    engine_decision = str(getattr(decision, "final_decision", ""))
    setup = str(getattr(decision, "setup_classification", ""))
    inputs = gather_inputs(decision, provider)

    if setup not in DIRECTIONAL_SETUPS or engine_decision not in ("WAIT", "QUALIFIED"):
        reasons = (f"engine decision {engine_decision} ({setup})",)
        return QualificationResult(OUTCOME_NO_OPPORTUNITY, engine_decision, reasons, inputs, evidence, None)

    if engine_decision == "WAIT":
        pending = tuple(getattr(decision, "failed_conditions", ()) or ()) or ("awaiting strategy confirmation",)
        return QualificationResult(OUTCOME_POTENTIAL, engine_decision, pending, inputs, evidence, plan)

    reasons: list[str] = []
    if str(getattr(decision, "risk_status", "")) != "APPROVED":
        reasons.append(f"risk not approved ({getattr(decision, 'risk_status', 'UNKNOWN')})")
    anchor5 = input_anchors(decision)["5m"]
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    if anchor5 is not None:
        age = (now_ist - (anchor5 + timedelta(minutes=5))).total_seconds()
        if age > INPUT_STALE_AFTER_SECONDS:
            reasons.append(f"inputs stale: 5m anchor closed {age:.0f}s ago (limit {INPUT_STALE_AFTER_SECONDS:.0f}s)")
    for item in inputs:
        if not item.complete:
            reasons.append(f"inputs not settled: {item.summary()}")
    if evidence.required and evidence.validated is not True:
        reasons.append(f"historical evidence not validated: {evidence.detail}")

    canonical: CanonicalCheck | None = None
    if not reasons:
        corrected = sum(i.corrected for i in inputs)
        if canonical_evaluator is None:
            if corrected:
                reasons.append(f"{VALUE_MISMATCH}: {corrected} stored input candle(s) differ from their canonical "
                               "version and no canonical re-evaluation is available")
        else:
            try:
                canonical, cdec, cintel = _canonical_check(decision, inputs, provider, canonical_evaluator)
            except Exception as exc:  # noqa: BLE001 - fail closed
                reasons.append(f"canonical re-evaluation failed ({type(exc).__name__})")
            else:
                if not canonical.agrees:
                    reasons.append(
                        f"canonical re-evaluation differs: provisional {engine_decision}/{setup}, canonical "
                        f"{canonical.final_decision}/{canonical.setup} (risk {canonical.risk_status})")
                else:
                    plan = provisional_plan(cdec, cintel, label="CANONICAL (verified inputs)") or plan
    outcome = OUTCOME_WAIT if reasons else OUTCOME_QUALIFIED
    return QualificationResult(outcome, engine_decision, tuple(reasons), inputs, evidence, plan, canonical)


def assert_paper_eligible(result: QualificationResult) -> None:
    """Guard for any future paper-candidate path. Never starts a session or places an order."""
    if not isinstance(result, QualificationResult) or result.outcome != OUTCOME_QUALIFIED:
        outcome = getattr(result, "outcome", "UNKNOWN")
        raise PaperQualificationError(f"paper candidate refused: qualification outcome is {outcome}")
    if not all(i.complete for i in result.inputs):
        raise PaperQualificationError("paper candidate refused: required input candles are not SETTLED")
    if result.canonical is not None and not result.canonical.agrees:
        raise PaperQualificationError("paper candidate refused: canonical re-evaluation disagrees")
