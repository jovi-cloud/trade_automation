"""Deterministic evidence agreement and conflict analysis for QORVEX M2.6.

Relationships are descriptive. A conflict is never resolved by forcing a single
bullish or bearish label; it is reported with what each department observes.
"""

from __future__ import annotations

from decimal import Decimal
from itertools import combinations
from typing import Mapping

from .models import (
    AGREE,
    AGREEMENT_UNAVAILABLE,
    CONFLICT,
    DEPT_BREADTH,
    DEPT_MACRO,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    DIRECTIONAL_DEPARTMENTS,
    DIRECTIONAL_STANCES,
    FRESH,
    OVERALL_ALIGNED_NEGATIVE,
    OVERALL_ALIGNED_NEUTRAL,
    OVERALL_ALIGNED_POSITIVE,
    OVERALL_INSUFFICIENT,
    OVERALL_MIXED,
    PARTIAL_AGREEMENT,
    STANCE_NEGATIVE,
    STANCE_NEUTRAL,
    STANCE_POSITIVE,
    STATUS_AVAILABLE,
    AgreementPair,
    Conflict,
    DepartmentAssessment,
)


def _directional(a: DepartmentAssessment | None) -> bool:
    return a is not None and a.usable and a.stance in DIRECTIONAL_STANCES


def relationship(stance_a: str, stance_b: str) -> str:
    if stance_a not in DIRECTIONAL_STANCES or stance_b not in DIRECTIONAL_STANCES:
        return AGREEMENT_UNAVAILABLE
    if stance_a == stance_b:
        return AGREE
    if {stance_a, stance_b} == {STANCE_POSITIVE, STANCE_NEGATIVE}:
        return CONFLICT
    return PARTIAL_AGREEMENT


def agreement_matrix(departments: Mapping[str, DepartmentAssessment]) -> tuple[AgreementPair, ...]:
    pairs = []
    for a, b in combinations(DIRECTIONAL_DEPARTMENTS, 2):
        da, db = departments.get(a), departments.get(b)
        sa = da.stance if _directional(da) else "UNAVAILABLE"
        sb = db.stance if _directional(db) else "UNAVAILABLE"
        rel = relationship(sa, sb)
        if rel == AGREEMENT_UNAVAILABLE:
            missing = [d for d, x in ((a, da), (b, db)) if not _directional(x)]
            desc = f"Cannot compare: no usable directional evidence from {', '.join(missing)}"
        else:
            desc = f"{a} {sa} vs {b} {sb}: {rel}"
        ids = tuple(sorted(set((da.evidence_ids if da else ()) + (db.evidence_ids if db else ()))))
        pairs.append(AgreementPair(a, b, rel, sa, sb, desc, ids if rel != AGREEMENT_UNAVAILABLE else ()))
    return tuple(pairs)


def _meaningful(*depts: DepartmentAssessment) -> tuple[bool, str]:
    problems = []
    for d in depts:
        if d.status != STATUS_AVAILABLE:
            problems.append(f"{d.department} status {d.status}")
        if d.freshness != FRESH:
            problems.append(f"{d.department} freshness {d.freshness}")
    if problems:
        return False, "Disagreement observed but evidence quality limits its weight: " + "; ".join(problems)
    return True, "Both departments are available and fresh; the disagreement is material to the assessment"


def _conflict(cid: str, desc: str, depts: tuple[DepartmentAssessment, ...], resolving: tuple[str, ...]) -> Conflict:
    meaningful, significance = _meaningful(*depts)
    return Conflict(
        conflict_id=cid,
        departments=tuple(d.department for d in depts),
        description=desc,
        observations={d.department: d.summary for d in depts},
        meaningful=meaningful,
        significance=significance,
        data_quality={d.department: d.status for d in depts},
        freshness={d.department: d.freshness for d in depts},
        resolving_evidence=resolving,
        evidence_ids=tuple(sorted({e for d in depts for e in d.evidence_ids})),
    )


def detect_conflicts(departments: Mapping[str, DepartmentAssessment]) -> tuple[Conflict, ...]:
    price = departments.get(DEPT_PRICE)
    breadth = departments.get(DEPT_BREADTH)
    sector = departments.get(DEPT_SECTOR)
    vol = departments.get(DEPT_VOLATILITY)
    macro = departments.get(DEPT_MACRO)
    out: list[Conflict] = []

    if _directional(price) and breadth is not None and breadth.usable:
        trend = breadth.key_metrics.get("breadth_trend")
        if price.stance == STANCE_POSITIVE and (breadth.stance == STANCE_NEGATIVE or trend == "BREADTH_DETERIORATION"):
            out.append(_conflict(
                "PRICE_POSITIVE_BREADTH_DETERIORATING",
                "NIFTY price structure is positive while constituent breadth is negative or deteriorating",
                (price, breadth),
                ("Breadth on the next completed session with the same point-in-time membership",
                 "Equal-weight versus index return over a longer horizon",
                 "Concentration report: whether a few heavyweights explain the index move"),
            ))
        elif price.stance == STANCE_NEGATIVE and (breadth.stance == STANCE_POSITIVE or trend == "BREADTH_EXPANSION"):
            out.append(_conflict(
                "PRICE_NEGATIVE_BREADTH_IMPROVING",
                "NIFTY price structure is negative while constituent breadth is positive or expanding",
                (price, breadth),
                ("Breadth persistence over further sessions", "Index regime after the next completed bars"),
            ))

    if _directional(price) and sector is not None and sector.usable:
        under = sector.key_metrics.get("underperforming_share")
        if price.stance == STANCE_POSITIVE and under is not None and Decimal(under) >= Decimal("0.65"):
            out.append(_conflict(
                "INDEX_POSITIVE_MOST_SECTORS_UNDERPERFORM",
                "Index price structure is positive while most sectors underperform the benchmark",
                (price, sector),
                ("Sector relative strength on a longer horizon", "Breadth concentration for the same as-of"),
            ))
        if price.stance == STANCE_POSITIVE and sector.condition == "CONCENTRATED_LEADERSHIP":
            out.append(_conflict(
                "INDEX_POSITIVE_SECTOR_LEADERSHIP_CONCENTRATED",
                "Index price structure is positive while sector leadership is concentrated in few sectors",
                (price, sector),
                ("Leadership persistence across additional sessions", "Breadth leadership breadth report"),
            ))
        if price.stance in (STANCE_POSITIVE, STANCE_NEGATIVE) and _directional(sector) \
                and relationship(price.stance, sector.stance) == CONFLICT:
            out.append(_conflict(
                "PRICE_VS_SECTOR_DIRECTION",
                f"Price structure is {price.stance} while absolute sector participation is {sector.stance}",
                (price, sector),
                ("Sector returns for the identical completed session", "Benchmark candle alignment check"),
            ))

    if price is not None and price.usable and vol is not None and vol.usable:
        if vol.condition == "EXPANDING" and price.condition in ("SIDEWAYS_RANGE", "VOLATILITY_CONTRACTION"):
            out.append(_conflict(
                "VOLATILITY_EXPANDING_PRICE_REGIME_STABLE",
                "Realised volatility is expanding although the price regime is range-bound or contracting",
                (price, vol),
                ("Genuine India VIX aligned to the price timeframe", "ATR% over the next completed bars"),
            ))

    if _directional(macro) and _directional(price) and macro.stance in (STANCE_POSITIVE, STANCE_NEGATIVE) \
            and relationship(macro.stance, price.stance) == CONFLICT:
        out.append(_conflict(
            "MACRO_VS_PRICE",
            f"Macro evidence reads {macro.stance} while price structure is {price.stance}",
            (macro, price),
            ("Next official releases after their publication timestamps",
             "Whether the macro interpretation map is validated for this horizon"),
        ))

    if _directional(breadth) and _directional(sector) and relationship(breadth.stance, sector.stance) == CONFLICT:
        out.append(_conflict(
            "BREADTH_VS_SECTOR",
            f"Constituent breadth reads {breadth.stance} while sector participation reads {sector.stance}",
            (breadth, sector),
            ("Constituent-to-sector mapping for the same membership", "Sector data for the identical session"),
        ))
    return tuple(out)


def overall_stance(departments: Mapping[str, DepartmentAssessment]) -> str:
    stances = [d.stance for k, d in departments.items() if k in DIRECTIONAL_DEPARTMENTS and _directional(d)]
    if len(stances) < 2:
        return OVERALL_INSUFFICIENT
    unique = set(stances)
    if unique == {STANCE_POSITIVE}:
        return OVERALL_ALIGNED_POSITIVE
    if unique == {STANCE_NEGATIVE}:
        return OVERALL_ALIGNED_NEGATIVE
    if unique == {STANCE_NEUTRAL}:
        return OVERALL_ALIGNED_NEUTRAL
    return OVERALL_MIXED
