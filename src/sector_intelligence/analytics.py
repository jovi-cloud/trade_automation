"""Deterministic relative-strength and NIFTY comparison analytics for QORVEX M2.2.

All calculations operate strictly on aligned, valid observations up to ``as_of``.
Missing or stale observations produce ``None`` and ``QUALITY_MISSING_DATA`` /
``QUALITY_STALE`` rather than fabricated returns or zero-filled gaps.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Mapping, Sequence

from .models import (
    QUALITY_INCOMPLETE_SESSION,
    QUALITY_MISSING_DATA,
    QUALITY_STALE,
    QUALITY_VALID,
    TREND_BEARISH,
    TREND_BULLISH,
    TREND_SIDEWAYS,
    TREND_UNAVAILABLE,
    SectorBreadthSummary,
    SectorCandle,
    SectorDefinition,
    SectorRelativeStrengthRow,
)


def _parse_dt(ts: str | datetime) -> datetime:
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _pct_return(start_close: Decimal, end_close: Decimal) -> float | None:
    if start_close <= 0:
        return None
    return round(float((end_close - start_close) / start_close) * 100.0, 4)


def _sample_std_pct(closes: Sequence[Decimal]) -> float | None:
    if len(closes) < 3:
        return None
    rets: list[float] = []
    for prev, curr in zip(closes[:-1], closes[1:]):
        r = _pct_return(prev, curr)
        if r is not None:
            rets.append(r)
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((x - mean) ** 2 for x in rets) / (len(rets) - 1)
    return round(math.sqrt(var), 4)


def _classify_trend(
    closes: Sequence[Decimal],
    primary_ret_pct: float | None,
) -> str:
    if primary_ret_pct is None or len(closes) < 2:
        return TREND_UNAVAILABLE
    latest = float(closes[-1])
    avg = sum(float(c) for c in closes) / len(closes)
    if primary_ret_pct >= 0.5 and latest > avg:
        return TREND_BULLISH
    if primary_ret_pct <= -0.5 and latest < avg:
        return TREND_BEARISH
    return TREND_SIDEWAYS


def compute_relative_strength_report(
    *,
    sectors: Sequence[SectorDefinition],
    candles_by_sector: Mapping[str, Sequence[SectorCandle]],
    benchmark_id: str = "NIFTY_50",
    timeframe: str = "1d",
    as_of: datetime | str,
    horizons: Sequence[int] = (1, 5, 20),
    stale_after_hours: float | None = None,
) -> tuple[list[SectorRelativeStrengthRow], SectorBreadthSummary]:
    """Compute aligned relative-strength metrics and deterministic sector rankings."""
    as_of_dt = _parse_dt(as_of)
    as_of_iso = as_of_dt.isoformat()
    ordered_horizons = tuple(sorted(set(int(h) for h in horizons if int(h) > 0)))
    if not ordered_horizons:
        ordered_horizons = (1, 5, 20)
    primary_h = ordered_horizons[1] if len(ordered_horizons) > 1 else ordered_horizons[0]
    short_h = ordered_horizons[0]
    long_h = ordered_horizons[-1]

    bench_candles = [
        c for c in candles_by_sector.get(benchmark_id, ())
        if _parse_dt(c.timestamp) <= as_of_dt and c.quality_status != QUALITY_INCOMPLETE_SESSION
    ]
    bench_by_ts: dict[str, SectorCandle] = {c.timestamp: c for c in bench_candles}
    bench_timestamps = sorted(bench_by_ts.keys(), key=_parse_dt)

    rows: list[SectorRelativeStrengthRow] = []
    rank_candidates: list[tuple[str, float]] = []

    for sec in sectors:
        if sec.sector_id == benchmark_id or sec.is_benchmark:
            continue

        raw_candles = [
            c for c in candles_by_sector.get(sec.sector_id, ())
            if _parse_dt(c.timestamp) <= as_of_dt
        ]
        if not raw_candles:
            rows.append(
                SectorRelativeStrengthRow(
                    sector_id=sec.sector_id,
                    display_name=sec.display_name,
                    timeframe=timeframe,
                    as_of=as_of_iso,
                    latest_timestamp=None,
                    latest_close=None,
                    horizon_returns_pct={h: None for h in ordered_horizons},
                    relative_to_nifty_pct={h: None for h in ordered_horizons},
                    momentum_delta_pct=None,
                    volatility_pct=None,
                    trend=TREND_UNAVAILABLE,
                    leadership_persistence=None,
                    rank=None,
                    quality_status=QUALITY_MISSING_DATA,
                    is_stale=True,
                    observation_mode=None,
                    source_id=None,
                    note="No observations available up to as_of.",
                )
            )
            continue

        latest_candle = max(raw_candles, key=lambda c: _parse_dt(c.timestamp))
        latest_dt = _parse_dt(latest_candle.timestamp)
        age_hours = (as_of_dt - latest_dt).total_seconds() / 3600.0
        is_stale = stale_after_hours is not None and age_hours > stale_after_hours

        if latest_candle.quality_status == QUALITY_INCOMPLETE_SESSION:
            quality = QUALITY_INCOMPLETE_SESSION
        elif is_stale:
            quality = QUALITY_STALE
        else:
            quality = QUALITY_VALID

        sec_by_ts = {
            c.timestamp: c
            for c in raw_candles
            if c.quality_status != QUALITY_INCOMPLETE_SESSION
        }
        # Strict timestamp alignment with benchmark (no silent forward-filling)
        aligned_ts = [ts for ts in bench_timestamps if ts in sec_by_ts]

        horizon_returns: dict[int, float | None] = {}
        rel_returns: dict[int, float | None] = {}
        for h in ordered_horizons:
            if len(aligned_ts) <= h:
                horizon_returns[h] = None
                rel_returns[h] = None
                continue
            end_ts = aligned_ts[-1]
            start_ts = aligned_ts[-(h + 1)]
            sec_ret = _pct_return(sec_by_ts[start_ts].close, sec_by_ts[end_ts].close)
            bench_ret = _pct_return(bench_by_ts[start_ts].close, bench_by_ts[end_ts].close)
            horizon_returns[h] = sec_ret
            rel_returns[h] = (
                round(sec_ret - bench_ret, 4)
                if sec_ret is not None and bench_ret is not None
                else None
            )

        # Momentum acceleration/deceleration: short-horizon relative return minus
        # per-bar scaled long-horizon relative return
        momentum_delta: float | None = None
        short_ret = horizon_returns.get(short_h)
        long_ret = horizon_returns.get(long_h)
        if short_ret is not None and long_ret is not None and long_h > short_h:
            scaled_long = long_ret * (short_h / long_h)
            momentum_delta = round(short_ret - scaled_long, 4)

        aligned_closes = [sec_by_ts[ts].close for ts in aligned_ts[-max(long_h, 5):]]
        vol_pct = _sample_std_pct(aligned_closes)
        primary_ret = horizon_returns.get(primary_h)
        trend = _classify_trend(aligned_closes, primary_ret)

        # Leadership persistence: share of trailing 1-bar aligned steps outperforming benchmark
        persistence: float | None = None
        if len(aligned_ts) >= 4:
            lookback = min(5, len(aligned_ts) - 1)
            wins = 0
            valid_steps = 0
            for idx in range(len(aligned_ts) - lookback, len(aligned_ts)):
                t0, t1 = aligned_ts[idx - 1], aligned_ts[idx]
                sr = _pct_return(sec_by_ts[t0].close, sec_by_ts[t1].close)
                br = _pct_return(bench_by_ts[t0].close, bench_by_ts[t1].close)
                if sr is not None and br is not None:
                    valid_steps += 1
                    if sr > br:
                        wins += 1
            if valid_steps > 0:
                persistence = round(wins / valid_steps, 4)

        primary_rel = rel_returns.get(primary_h)
        if primary_rel is None and quality == QUALITY_VALID:
            quality = QUALITY_MISSING_DATA

        if quality == QUALITY_VALID and primary_rel is not None:
            rank_candidates.append((sec.sector_id, primary_rel))

        rows.append(
            SectorRelativeStrengthRow(
                sector_id=sec.sector_id,
                display_name=sec.display_name,
                timeframe=timeframe,
                as_of=as_of_iso,
                latest_timestamp=latest_candle.timestamp,
                latest_close=latest_candle.close,
                horizon_returns_pct=horizon_returns,
                relative_to_nifty_pct=rel_returns,
                momentum_delta_pct=momentum_delta,
                volatility_pct=vol_pct,
                trend=trend,
                leadership_persistence=persistence,
                rank=None,
                quality_status=quality,
                is_stale=is_stale,
                observation_mode=latest_candle.observation_mode,
                source_id=latest_candle.source_id,
                note=None if quality == QUALITY_VALID else f"Excluded from valid ranking due to {quality}.",
            )
        )

    # Deterministic ranking: highest relative return first, tie-break by sector_id
    rank_candidates.sort(key=lambda item: (-item[1], item[0]))
    rank_map = {sec_id: idx + 1 for idx, (sec_id, _) in enumerate(rank_candidates)}

    final_rows: list[SectorRelativeStrengthRow] = []
    outperforming = 0
    underperforming = 0
    for r in rows:
        assigned_rank = rank_map.get(r.sector_id)
        if assigned_rank is not None:
            rel_val = r.relative_to_nifty_pct.get(primary_h)
            if rel_val is not None:
                if rel_val > 0:
                    outperforming += 1
                elif rel_val < 0:
                    underperforming += 1
        final_rows.append(
            SectorRelativeStrengthRow(
                sector_id=r.sector_id,
                display_name=r.display_name,
                timeframe=r.timeframe,
                as_of=r.as_of,
                latest_timestamp=r.latest_timestamp,
                latest_close=r.latest_close,
                horizon_returns_pct=r.horizon_returns_pct,
                relative_to_nifty_pct=r.relative_to_nifty_pct,
                momentum_delta_pct=r.momentum_delta_pct,
                volatility_pct=r.volatility_pct,
                trend=r.trend,
                leadership_persistence=r.leadership_persistence,
                rank=assigned_rank,
                quality_status=r.quality_status,
                is_stale=r.is_stale,
                observation_mode=r.observation_mode,
                source_id=r.source_id,
                note=r.note,
            )
        )

    final_rows.sort(key=lambda r: (r.rank is None, r.rank if r.rank is not None else 9999, r.sector_id))

    evaluated = len(rank_candidates)
    unavailable = len(final_rows) - evaluated
    if evaluated == 0:
        participation = "INSUFFICIENT_DATA"
    elif outperforming / evaluated >= 0.65:
        participation = "BROAD_STRENGTH"
    elif underperforming / evaluated >= 0.65:
        participation = "BROAD_WEAKNESS"
    elif outperforming > 0 and outperforming / evaluated <= 0.35:
        participation = "CONCENTRATED_LEADERSHIP"
    else:
        participation = "MIXED_PARTICIPATION"

    breadth = SectorBreadthSummary(
        benchmark_id=benchmark_id,
        timeframe=timeframe,
        as_of=as_of_iso,
        evaluated_sectors=evaluated,
        unavailable_sectors=unavailable,
        outperforming_benchmark=outperforming,
        underperforming_benchmark=underperforming,
        participation_regime=participation,
    )
    return final_rows, breadth
