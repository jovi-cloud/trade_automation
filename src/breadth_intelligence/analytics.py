"""Deterministic breadth analytics for QORVEX M2.4.

Every function takes the evaluation timestamp explicitly and ignores any observation
after it, so results never depend on data that was not yet available. Missing or
unusable data is reported as an exclusion and never becomes a zero return.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Mapping, Sequence

from .models import (
    EXCL_INSUFFICIENT_HISTORY,
    EXCL_NO_OBSERVATION,
    EXCL_QUALITY,
    EXCL_STALE,
    LEADERSHIP_BROAD,
    LEADERSHIP_CONCENTRATED,
    QUALITY_VALID,
    REGIME_BROAD_NEGATIVE,
    REGIME_BROAD_POSITIVE,
    REGIME_INSUFFICIENT_DATA,
    REGIME_MIXED,
    REGIME_NARROW_NEGATIVE,
    REGIME_NARROW_POSITIVE,
    REGIME_UNKNOWN,
    STATUS_AVAILABLE,
    STATUS_PARTIAL,
    STATUS_UNAVAILABLE,
    TREND_DETERIORATING,
    TREND_EXPANDING,
    TREND_STABLE,
    WEIGHTS_UNAVAILABLE_INCOMPLETE,
    WEIGHTS_UNAVAILABLE_NOT_AUTHORISED,
    AdvanceDeclineReport,
    BreadthRegimeReport,
    BreadthSnapshotPoint,
    BreadthValidationError,
    ConcentrationReport,
    ConstituentReturn,
    ConstituentWeight,
    Coverage,
    LeadershipReport,
    MovingAverageParticipationReport,
    MovingAverageWindowResult,
    ParticipationReport,
    PriceObservation,
    WeightedContribution,
    parse_utc,
    to_utc_iso,
)


HUNDRED = Decimal("100")


@dataclass(frozen=True)
class BreadthAnalyticsConfig:
    """Research thresholds. Not trading risk configuration; changing them never affects execution.

    return_periods: observations between the reference and latest close for advance/decline.
    participation_return_periods: return window for the participation report.
    stale_after_seconds: a latest observation older than this (vs as_of) is excluded as stale.
    unchanged_tolerance_pct: |return| <= tolerance counts as unchanged.
    momentum_lag: snapshots back used for breadth momentum (net-advance % change).
    history_points: breadth snapshots evaluated for momentum/persistence/leadership history.
    trend_threshold_pct: |momentum| >= threshold => expansion / deterioration.
    min_coverage_pct / min_valid_constituents: below either => INSUFFICIENT_DATA regime.
    broad_threshold_pct: advance (decline) % at or above => broad positive (negative).
    narrow_max_pct: positive (negative) direction with advance (decline) % at or below => narrow.
    concentrated_share_pct: top-N share of positive returns at or above => concentrated leadership.
    """

    return_periods: int = 1
    participation_return_periods: int = 5
    stale_after_seconds: float = 5 * 24 * 3600.0
    unchanged_tolerance_pct: Decimal = Decimal("0")
    ma_windows: tuple[int, ...] = (20, 50, 200)
    momentum_lag: int = 5
    history_points: int = 10
    trend_threshold_pct: Decimal = Decimal("10")
    min_coverage_pct: Decimal = Decimal("80")
    min_valid_constituents: int = 5
    broad_threshold_pct: Decimal = Decimal("65")
    narrow_max_pct: Decimal = Decimal("50")
    top_n: int = 5
    concentrated_share_pct: Decimal = Decimal("60")

    def __post_init__(self) -> None:
        if self.return_periods < 1 or self.participation_return_periods < 1:
            raise BreadthValidationError("return periods must be >= 1")
        if self.stale_after_seconds <= 0:
            raise BreadthValidationError("stale_after_seconds must be positive")
        if any(w < 2 for w in self.ma_windows):
            raise BreadthValidationError("moving-average windows must be >= 2")
        if self.momentum_lag < 1 or self.history_points < 1 or self.top_n < 1:
            raise BreadthValidationError("momentum_lag, history_points and top_n must be >= 1")
        if self.unchanged_tolerance_pct < 0:
            raise BreadthValidationError("unchanged_tolerance_pct must be >= 0")


def _pct(part: int, whole: int) -> Decimal | None:
    return None if whole == 0 else Decimal(part) / Decimal(whole) * HUNDRED


def _causal(observations: Sequence[PriceObservation], as_of: datetime) -> list[PriceObservation]:
    cutoff = to_utc_iso(as_of)
    return sorted(
        (o for o in observations if to_utc_iso(o.observation_timestamp) <= cutoff),
        key=lambda o: o.observation_timestamp,
    )


def _latest_usable(
    observations: Sequence[PriceObservation], as_of: datetime, config: BreadthAnalyticsConfig
) -> tuple[list[PriceObservation], str | None]:
    """VALID causal history ending at a fresh, VALID latest observation, or an exclusion reason."""
    causal = _causal(observations, as_of)
    if not causal:
        return [], EXCL_NO_OBSERVATION
    if causal[-1].quality_status != QUALITY_VALID:
        return [], EXCL_QUALITY
    if (as_of - parse_utc(causal[-1].observation_timestamp)) > timedelta(seconds=config.stale_after_seconds):
        return [], EXCL_STALE
    return [o for o in causal if o.quality_status == QUALITY_VALID], None


def constituent_return(
    constituent_id: str,
    observations: Sequence[PriceObservation],
    as_of: datetime | str,
    config: BreadthAnalyticsConfig,
    *,
    periods: int,
) -> ConstituentReturn:
    """Close-to-close % return over `periods` of the constituent's own VALID observations."""
    as_of_dt = parse_utc(as_of)
    valid, reason = _latest_usable(observations, as_of_dt, config)
    if reason is not None:
        latest = _causal(observations, as_of_dt)
        return ConstituentReturn(
            constituent_id, latest[-1].observation_timestamp if latest else None, None, None, reason
        )
    if len(valid) < periods + 1:
        return ConstituentReturn(constituent_id, valid[-1].observation_timestamp, None, None, EXCL_INSUFFICIENT_HISTORY)
    latest, ref = valid[-1], valid[-1 - periods]
    ret = (latest.close / ref.close - 1) * HUNDRED
    return ConstituentReturn(constituent_id, latest.observation_timestamp, ref.observation_timestamp, ret, None)


def compute_returns(
    member_ids: Sequence[str],
    series: Mapping[str, Sequence[PriceObservation]],
    as_of: datetime | str,
    config: BreadthAnalyticsConfig,
    *,
    periods: int,
) -> tuple[list[ConstituentReturn], Coverage]:
    returns = [
        constituent_return(cid, series.get(cid, ()), as_of, config, periods=periods) for cid in sorted(member_ids)
    ]
    excluded = tuple((r.constituent_id, r.exclusion_reason) for r in returns if r.exclusion_reason is not None)
    return returns, Coverage(len(returns), len(returns) - len(excluded), excluded)


def _status(coverage: Coverage) -> str:
    if coverage.valid_count == 0:
        return STATUS_UNAVAILABLE
    return STATUS_AVAILABLE if coverage.valid_count == coverage.member_count else STATUS_PARTIAL


def advance_decline(
    member_ids: Sequence[str],
    series: Mapping[str, Sequence[PriceObservation]],
    as_of: datetime | str,
    config: BreadthAnalyticsConfig,
    *,
    periods: int | None = None,
) -> AdvanceDeclineReport:
    """Denominator is the count of members with a valid return; excluded members are listed in coverage."""
    periods = config.return_periods if periods is None else periods
    returns, coverage = compute_returns(member_ids, series, as_of, config, periods=periods)
    as_of_iso = to_utc_iso(as_of)
    if coverage.valid_count == 0:
        return AdvanceDeclineReport(
            as_of_iso, periods, STATUS_UNAVAILABLE, coverage, None, None, None, None, None, None, None, None,
            note="NO_VALID_CONSTITUENT_RETURNS",
        )
    tol = config.unchanged_tolerance_pct
    adv = sum(1 for r in returns if r.return_pct is not None and r.return_pct > tol)
    dec = sum(1 for r in returns if r.return_pct is not None and r.return_pct < -tol)
    unch = coverage.valid_count - adv - dec
    ratio = None if dec == 0 else Decimal(adv) / Decimal(dec)
    return AdvanceDeclineReport(
        as_of=as_of_iso,
        return_periods=periods,
        status=_status(coverage),
        coverage=coverage,
        advancing=adv,
        declining=dec,
        unchanged=unch,
        net_advances=adv - dec,
        advance_decline_ratio=ratio,
        advance_pct=_pct(adv, coverage.valid_count),
        decline_pct=_pct(dec, coverage.valid_count),
        unchanged_pct=_pct(unch, coverage.valid_count),
        note="ADVANCE_DECLINE_RATIO_UNDEFINED_NO_DECLINERS" if dec == 0 else None,
    )


def moving_average_participation(
    member_ids: Sequence[str],
    series: Mapping[str, Sequence[PriceObservation]],
    as_of: datetime | str,
    config: BreadthAnalyticsConfig,
) -> MovingAverageParticipationReport:
    """% of members whose latest close is strictly above the simple MA of their last N VALID closes."""
    as_of_dt = parse_utc(as_of)
    usable = {cid: _latest_usable(series.get(cid, ()), as_of_dt, config) for cid in sorted(member_ids)}
    windows: list[MovingAverageWindowResult] = []
    for window in config.ma_windows:
        above = 0
        at_or_below = 0
        excluded: list[tuple[str, str]] = []
        for cid, (valid, reason) in usable.items():
            if reason is not None:
                excluded.append((cid, reason))
                continue
            if len(valid) < window:
                excluded.append((cid, EXCL_INSUFFICIENT_HISTORY))
                continue
            closes = [o.close for o in valid[-window:]]
            sma = sum(closes, Decimal("0")) / Decimal(window)
            if closes[-1] > sma:
                above += 1
            else:
                at_or_below += 1
        valid_count = above + at_or_below
        windows.append(
            MovingAverageWindowResult(
                window=window,
                status=STATUS_UNAVAILABLE if valid_count == 0 else (
                    STATUS_AVAILABLE if not excluded else STATUS_PARTIAL
                ),
                valid_count=valid_count,
                above_count=above if valid_count else None,
                at_or_below_count=at_or_below if valid_count else None,
                pct_above=_pct(above, valid_count),
                excluded=tuple(excluded),
            )
        )
    return MovingAverageParticipationReport(to_utc_iso(as_of_dt), len(member_ids), tuple(windows))


def _net_advance_pct(ad: AdvanceDeclineReport) -> Decimal | None:
    if ad.advancing is None or ad.declining is None or ad.coverage.valid_count == 0:
        return None
    return Decimal(ad.advancing - ad.declining) / Decimal(ad.coverage.valid_count) * HUNDRED


def _streak(history: Sequence[AdvanceDeclineReport], attr: str) -> int | None:
    if not history or getattr(history[-1], attr) is None:
        return None
    count = 0
    for ad in reversed(history):
        value = getattr(ad, attr)
        if value is None or value <= Decimal("50"):
            break
        count += 1
    return count


def participation_report(history: Sequence[AdvanceDeclineReport], config: BreadthAnalyticsConfig) -> ParticipationReport:
    """`history` is chronological advance/decline snapshots (point-in-time membership each); last is current."""
    if not history:
        raise BreadthValidationError("participation_report requires at least the current snapshot")
    current = history[-1]
    points = tuple(
        BreadthSnapshotPoint(ad.as_of, ad.advance_pct, ad.decline_pct, _net_advance_pct(ad), ad.coverage.coverage_pct)
        for ad in history
    )
    momentum: Decimal | None = None
    if len(history) > config.momentum_lag:
        now_net = _net_advance_pct(current)
        then_net = _net_advance_pct(history[-1 - config.momentum_lag])
        if now_net is not None and then_net is not None:
            momentum = now_net - then_net
    trend: str | None = None
    if momentum is not None:
        if momentum >= config.trend_threshold_pct:
            trend = TREND_EXPANDING
        elif momentum <= -config.trend_threshold_pct:
            trend = TREND_DETERIORATING
        else:
            trend = TREND_STABLE
    return ParticipationReport(
        as_of=current.as_of,
        return_periods=current.return_periods,
        status=current.status,
        coverage=current.coverage,
        positive_pct=current.advance_pct,
        negative_pct=current.decline_pct,
        breadth_momentum=momentum,
        momentum_lag=config.momentum_lag,
        trend=trend,
        positive_persistence=_streak(history, "advance_pct"),
        negative_persistence=_streak(history, "decline_pct"),
        history=points,
    )


def _top_share(values: Sequence[Decimal], n: int) -> Decimal | None:
    total = sum(values, Decimal("0"))
    if total <= 0:
        return None
    return sum(sorted(values, reverse=True)[:n], Decimal("0")) / total * HUNDRED


def _sign(value: Decimal) -> int:
    return (value > 0) - (value < 0)


def concentration_report(
    returns: Sequence[ConstituentReturn],
    coverage: Coverage,
    as_of: datetime | str,
    config: BreadthAnalyticsConfig,
    *,
    weights: Mapping[str, ConstituentWeight] | None,
    index_return_pct: Decimal | None,
) -> ConcentrationReport:
    """Equal-weight return concentration plus weighted contribution only when authorised weights cover every member."""
    valid = [r for r in returns if r.return_pct is not None]
    top_n = config.top_n
    if not valid:
        return ConcentrationReport(
            to_utc_iso(as_of), STATUS_UNAVAILABLE, coverage, top_n, None, None, None, None, index_return_pct, None,
            WeightedContribution(WEIGHTS_UNAVAILABLE_NOT_AUTHORISED if not weights else STATUS_UNAVAILABLE, top_n),
        )
    positives = [r.return_pct for r in valid if r.return_pct > 0]
    negatives = [r for r in valid if r.return_pct < 0]
    mean_ret = sum((r.return_pct for r in valid), Decimal("0")) / Decimal(len(valid))
    agreement: str | None = None
    if index_return_pct is not None:
        s_eq, s_idx = _sign(mean_ret), _sign(index_return_pct)
        agreement = "NEUTRAL" if s_eq == 0 or s_idx == 0 else ("AGREE" if s_eq == s_idx else "DIVERGENT")

    if not weights:
        weighted = WeightedContribution(WEIGHTS_UNAVAILABLE_NOT_AUTHORISED, top_n)
    elif any(r.constituent_id not in weights for r in valid):
        weighted = WeightedContribution(WEIGHTS_UNAVAILABLE_INCOMPLETE, top_n)
    else:
        contributions = sorted(
            ((r.constituent_id, weights[r.constituent_id].weight_pct * r.return_pct / HUNDRED) for r in valid),
            key=lambda kv: (-abs(kv[1]), kv[0]),
        )
        abs_total = sum((abs(c) for _, c in contributions), Decimal("0"))
        share = None if abs_total == 0 else sum((abs(c) for _, c in contributions[:top_n]), Decimal("0")) / abs_total * HUNDRED
        weighted = WeightedContribution(STATUS_AVAILABLE, top_n, share, tuple(contributions))

    return ConcentrationReport(
        as_of=to_utc_iso(as_of),
        status=_status(coverage),
        coverage=coverage,
        top_n=top_n,
        positive_driver_count=len(positives),
        negative_driver_count=len(negatives),
        top_n_positive_return_share_pct=_top_share(positives, top_n),
        equal_weight_mean_return_pct=mean_ret,
        index_return_pct=index_return_pct,
        index_direction_agreement=agreement,
        weighted_contribution=weighted,
    )


def _ranked(returns: Sequence[ConstituentReturn]) -> list[tuple[str, Decimal]]:
    valid = [(r.constituent_id, r.return_pct) for r in returns if r.return_pct is not None]
    return sorted(valid, key=lambda kv: (-kv[1], kv[0]))


def leadership_report(
    history: Sequence[tuple[str, Sequence[ConstituentReturn], Coverage]],
    config: BreadthAnalyticsConfig,
) -> LeadershipReport:
    """`history` is chronological (timestamp, returns, coverage) evaluated point-in-time; last is current."""
    if not history:
        raise BreadthValidationError("leadership_report requires at least the current snapshot")
    top_n = config.top_n
    as_of, current_returns, coverage = history[-1]
    ranked = _ranked(current_returns)
    timestamps = tuple(ts for ts, _, _ in history)
    if not ranked:
        return LeadershipReport(as_of, STATUS_UNAVAILABLE, coverage, top_n, (), (), (), None, None, timestamps)

    leaders = tuple(ranked[:top_n])
    laggards = tuple(sorted(ranked, key=lambda kv: (kv[1], kv[0]))[:top_n])
    leader_sets = [{cid for cid, _ in _ranked(rets)[:top_n]} for _, rets, _ in history]

    persistence: list[tuple[str, int]] = []
    for cid, _ in leaders:
        streak = 0
        for s in reversed(leader_sets):
            if cid not in s:
                break
            streak += 1
        persistence.append((cid, streak))

    rotation: Decimal | None = None
    if len(leader_sets) >= 2 and leader_sets[-2]:
        current_set = leader_sets[-1]
        rotation = Decimal(1) - Decimal(len(current_set & leader_sets[-2])) / Decimal(len(current_set))

    breadth: str | None = None
    if coverage.valid_count >= config.min_valid_constituents:
        share = _top_share([ret for _, ret in ranked if ret > 0], top_n)
        if share is not None:
            breadth = LEADERSHIP_CONCENTRATED if share >= config.concentrated_share_pct else LEADERSHIP_BROAD

    return LeadershipReport(
        as_of=as_of,
        status=_status(coverage),
        coverage=coverage,
        top_n=top_n,
        leaders=leaders,
        laggards=laggards,
        leader_persistence=tuple(persistence),
        rotation_rate=rotation,
        leadership_breadth=breadth,
        history_timestamps=timestamps,
    )


def classify_regime(
    ad: AdvanceDeclineReport,
    config: BreadthAnalyticsConfig,
    *,
    direction_return_pct: Decimal | None,
    direction_basis: str | None,
) -> BreadthRegimeReport:
    """Descriptive participation regime. Not a buy/sell signal."""
    coverage_pct = ad.coverage.coverage_pct
    reasons: list[str] = []

    def report(regime: str) -> BreadthRegimeReport:
        return BreadthRegimeReport(
            ad.as_of, regime, direction_basis, direction_return_pct, ad.advance_pct, ad.decline_pct,
            coverage_pct, tuple(reasons),
        )

    if ad.coverage.member_count == 0:
        reasons.append("NO_POINT_IN_TIME_MEMBERSHIP")
        return report(REGIME_UNKNOWN)
    if ad.coverage.valid_count == 0:
        reasons.extend(sorted({reason for _, reason in ad.coverage.excluded}))
        return report(REGIME_UNKNOWN)
    if ad.coverage.valid_count < config.min_valid_constituents:
        reasons.append(f"VALID_CONSTITUENTS_BELOW_{config.min_valid_constituents}")
    if coverage_pct is not None and coverage_pct < config.min_coverage_pct:
        reasons.append(f"COVERAGE_BELOW_{config.min_coverage_pct}_PCT")
    if reasons:
        return report(REGIME_INSUFFICIENT_DATA)

    adv, dec = ad.advance_pct, ad.decline_pct
    assert adv is not None and dec is not None
    if adv >= config.broad_threshold_pct:
        reasons.append("ADVANCE_PCT_AT_OR_ABOVE_BROAD_THRESHOLD")
        return report(REGIME_BROAD_POSITIVE)
    if dec >= config.broad_threshold_pct:
        reasons.append("DECLINE_PCT_AT_OR_ABOVE_BROAD_THRESHOLD")
        return report(REGIME_BROAD_NEGATIVE)
    if direction_return_pct is not None and direction_return_pct > 0 and adv <= config.narrow_max_pct:
        reasons.append("POSITIVE_DIRECTION_WITH_MINORITY_ADVANCING")
        return report(REGIME_NARROW_POSITIVE)
    if direction_return_pct is not None and direction_return_pct < 0 and dec <= config.narrow_max_pct:
        reasons.append("NEGATIVE_DIRECTION_WITH_MINORITY_DECLINING")
        return report(REGIME_NARROW_NEGATIVE)
    reasons.append("NO_BROAD_OR_NARROW_CONDITION_MET" if direction_return_pct is not None else "DIRECTION_UNAVAILABLE")
    return report(REGIME_MIXED)
