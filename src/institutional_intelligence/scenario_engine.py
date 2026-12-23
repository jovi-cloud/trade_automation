"""Deterministic conditional research scenarios for QORVEX M2.6.

Scenarios are conditional descriptions, not forecasts. They carry no probability
(no empirically validated model exists) and no price target. Confirmation
conditions are forward-looking and are therefore never marked as met here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Callable, Mapping

from .models import (
    DEPT_BREADTH,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    SCENARIO_ACTIVE_WATCH,
    SCENARIO_INSUFFICIENT,
    SCENARIO_INVALIDATED,
    SCENARIO_NOT_MET,
    STANCE_NEGATIVE,
    STANCE_POSITIVE,
    Condition,
    DepartmentAssessment,
    Scenario,
)


Depts = Mapping[str, DepartmentAssessment]
HORIZON = "NEXT_1_TO_5_COMPLETED_SESSIONS (observation window for conditions; not a forecast horizon)"


def _cond(depts: Depts, dept: str, description: str, test: Callable[[DepartmentAssessment], bool | None]) -> Condition:
    d = depts.get(dept)
    if d is None or not d.usable:
        return Condition(description, dept, None, (), f"{dept} evidence unavailable")
    result = test(d)
    return Condition(description, dept, result, d.evidence_ids if result is not None else (),
                     None if result is not None else "required metric unavailable")


def _future(dept: str, description: str) -> Condition:
    return Condition(description, dept, None, (), "AWAITING_FUTURE_OBSERVATION")


def _metric_decimal(d: DepartmentAssessment, key: str) -> Decimal | None:
    v = d.key_metrics.get(key)
    return None if v is None else Decimal(str(v))


def _ge(d: DepartmentAssessment, key: str, threshold: str) -> bool | None:
    v = _metric_decimal(d, key)
    return None if v is None else v >= Decimal(threshold)


def _status(pre: tuple[Condition, ...], inval: tuple[Condition, ...]) -> str:
    if any(c.met is True for c in inval):
        return SCENARIO_INVALIDATED
    if any(c.met is None for c in pre):
        return SCENARIO_INSUFFICIENT
    if any(c.met is False for c in pre):
        return SCENARIO_NOT_MET
    return SCENARIO_ACTIVE_WATCH


def _scenario(sid: str, description: str, depts: Depts, departments: tuple[str, ...],
              pre: tuple[Condition, ...], confirm: tuple[Condition, ...], inval: tuple[Condition, ...]) -> Scenario:
    support = tuple(sorted({e for c in pre + inval if c.met is not None for e in c.evidence_ids}))
    quality = {d: (depts[d].status if d in depts else "NOT_CONFIGURED") for d in departments}
    return Scenario(
        scenario_id=sid, description=description, status=_status(pre, inval), departments=departments,
        preconditions=pre, confirmation_conditions=confirm, invalidation_conditions=inval,
        supporting_evidence=support, data_quality=quality, time_horizon=HORIZON,
    )


def evaluate_scenarios(depts: Depts) -> tuple[Scenario, ...]:
    breadth_trend = lambda d: d.key_metrics.get("breadth_trend")  # noqa: E731

    s1 = _scenario(
        "CONTINUED_POSITIVE_PARTICIPATION",
        "Index strength is accompanied by broad constituent and sector participation",
        depts, (DEPT_PRICE, DEPT_BREADTH, DEPT_SECTOR),
        pre=(
            _cond(depts, DEPT_PRICE, "Price structure stance is POSITIVE", lambda d: d.stance == STANCE_POSITIVE),
            _cond(depts, DEPT_BREADTH, "Breadth regime is BROAD_POSITIVE_PARTICIPATION",
                  lambda d: d.condition == "BROAD_POSITIVE_PARTICIPATION"),
            _cond(depts, DEPT_SECTOR, "Sector participation is not NEGATIVE", lambda d: d.stance != STANCE_NEGATIVE),
        ),
        confirm=(
            _future(DEPT_BREADTH, "Advance share stays at or above 60% on the next completed session"),
            _future(DEPT_PRICE, "Regime remains TRENDING_BULLISH after the next completed bars"),
        ),
        inval=(
            _cond(depts, DEPT_BREADTH, "Breadth trend is BREADTH_DETERIORATION",
                  lambda d: None if breadth_trend(d) is None else breadth_trend(d) == "BREADTH_DETERIORATION"),
            _cond(depts, DEPT_PRICE, "Price structure stance is NEGATIVE", lambda d: d.stance == STANCE_NEGATIVE),
            _cond(depts, DEPT_BREADTH, "Net advances are negative",
                  lambda d: None if d.key_metrics.get("net_advances") is None else d.key_metrics["net_advances"] < 0),
        ),
    )
    s2 = _scenario(
        "NARROWING_LEADERSHIP",
        "Index strength rests on a narrowing set of constituents or sectors",
        depts, (DEPT_PRICE, DEPT_BREADTH, DEPT_SECTOR),
        pre=(
            _cond(depts, DEPT_PRICE, "Price structure stance is POSITIVE", lambda d: d.stance == STANCE_POSITIVE),
            _cond(depts, DEPT_BREADTH, "Breadth regime is NARROW_POSITIVE or leadership is CONCENTRATED",
                  lambda d: d.condition == "NARROW_POSITIVE_PARTICIPATION"
                  or d.key_metrics.get("leadership_breadth") == "CONCENTRATED_LEADERSHIP"),
        ),
        confirm=(
            _future(DEPT_BREADTH, "Top-N share of positive returns rises on the next completed session"),
            _future(DEPT_SECTOR, "Sector participation regime becomes or stays CONCENTRATED_LEADERSHIP"),
        ),
        inval=(
            _cond(depts, DEPT_BREADTH, "Breadth regime is BROAD_POSITIVE_PARTICIPATION",
                  lambda d: d.condition == "BROAD_POSITIVE_PARTICIPATION"),
            _cond(depts, DEPT_SECTOR, "Sector participation regime is BROAD_STRENGTH",
                  lambda d: d.condition == "BROAD_STRENGTH"),
        ),
    )
    s3 = _scenario(
        "VOLATILITY_EXPANSION",
        "Volatility is expanding relative to its recent baseline",
        depts, (DEPT_VOLATILITY, DEPT_PRICE),
        pre=(
            _cond(depts, DEPT_VOLATILITY, "Realised volatility state is EXPANDING or VIX regime is elevated/shock",
                  lambda d: d.condition == "EXPANDING"
                  or d.key_metrics.get("vix_regime") in ("ELEVATED_VOLATILITY", "VOLATILITY_SHOCK")),
        ),
        confirm=(
            _future(DEPT_VOLATILITY, "ATR% is higher after the next completed bars"),
            _future(DEPT_VOLATILITY, "Genuine India VIX regime is ELEVATED or SHOCK at the next observation"),
        ),
        inval=(
            _cond(depts, DEPT_VOLATILITY, "Realised volatility state is CONTRACTING",
                  lambda d: None if d.key_metrics.get("realised_vol_state") is None
                  else d.key_metrics["realised_vol_state"] == "CONTRACTING"),
        ),
    )
    s4 = _scenario(
        "BREADTH_DETERIORATION",
        "Constituent participation is weakening while the index has not turned negative",
        depts, (DEPT_BREADTH, DEPT_PRICE),
        pre=(
            _cond(depts, DEPT_BREADTH, "Breadth trend is BREADTH_DETERIORATION or breadth stance is NEGATIVE",
                  lambda d: breadth_trend(d) == "BREADTH_DETERIORATION" or d.stance == STANCE_NEGATIVE),
            _cond(depts, DEPT_PRICE, "Price structure stance is not NEGATIVE", lambda d: d.stance != STANCE_NEGATIVE),
        ),
        confirm=(
            _future(DEPT_BREADTH, "Net advances remain negative on the next completed session"),
            _future(DEPT_BREADTH, "Share of constituents above their moving averages falls further"),
        ),
        inval=(
            _cond(depts, DEPT_BREADTH, "Breadth trend is BREADTH_EXPANSION",
                  lambda d: None if breadth_trend(d) is None else breadth_trend(d) == "BREADTH_EXPANSION"),
            _cond(depts, DEPT_BREADTH, "Advance share is at or above 60%", lambda d: _ge(d, "advance_pct", "60")),
        ),
    )
    s5 = _scenario(
        "PARTICIPATION_RECOVERY",
        "Participation is recovering from a negative or mixed state",
        depts, (DEPT_BREADTH, DEPT_SECTOR),
        pre=(
            _cond(depts, DEPT_BREADTH, "Breadth stance is not POSITIVE", lambda d: d.stance != STANCE_POSITIVE),
            _cond(depts, DEPT_BREADTH, "Breadth trend is BREADTH_EXPANSION",
                  lambda d: None if breadth_trend(d) is None else breadth_trend(d) == "BREADTH_EXPANSION"),
        ),
        confirm=(
            _future(DEPT_BREADTH, "Breadth regime turns BROAD_POSITIVE_PARTICIPATION"),
            _future(DEPT_SECTOR, "More sectors post positive primary-horizon returns"),
        ),
        inval=(
            _cond(depts, DEPT_BREADTH, "Breadth trend is BREADTH_DETERIORATION",
                  lambda d: None if breadth_trend(d) is None else breadth_trend(d) == "BREADTH_DETERIORATION"),
        ),
    )
    return (s1, s2, s3, s4, s5)
