"""Historical data validation and dataset-quality reporting for M3.

Source values are never modified. Problems are recorded as findings; affected
records and sessions are excluded from analysis with a reason. Expected session
bar counts come from the NSE calendar (special and short sessions are not
assumed to contain 75 five-minute candles).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Sequence

from src.market_data.calendar import NseMarketCalendar

from .models import (
    ALL_PURPOSES,
    ENGINE_VERSION,
    PARTITION_SYNTHETIC,
    PURPOSE_HYPOTHESIS_TESTING,
    PURPOSE_PRICE_STRUCTURE,
    PURPOSE_TREND_REGIME,
    PURPOSE_VOLATILITY,
    PURPOSE_VOLUME_VWAP,
    SEV_EXCLUDE,
    SEV_INFO,
    SEV_WARN,
    Candle,
    DatasetInfo,
    QualityFinding,
    QualityReport,
    RawRecord,
)
from .timeutil import parse_ist

OUTLIER_RANGE_MULTIPLE = 12.0
OUTLIER_RETURN_MULTIPLE = 15.0
MIN_CLEAN_SESSIONS_FOR_RESEARCH = 20
_DETAIL_CAP = 500


@dataclass(frozen=True)
class QualityAssessment:
    report: QualityReport
    clean_candles: tuple[Candle, ...]       # valid records in clean sessions, sorted
    valid_candles: tuple[Candle, ...]       # every record with valid timestamp/OHLC and in an expected slot


def _dec(raw: str | None) -> Decimal | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        v = Decimal(str(raw).strip())
    except InvalidOperation:
        return None
    return v if v.is_finite() else None


def assess_quality(info: DatasetInfo, records: Sequence[RawRecord], calendar: NseMarketCalendar, *,
                   timeframe: str = "5m") -> QualityAssessment:
    findings: list[QualityFinding] = []
    excluded_rows: dict[int, str] = {}
    excluded_sessions: dict[str, str] = {}

    def add(code, severity, scope, detail, *, session=None, ts=None, row=None):
        findings.append(QualityFinding(code, severity, scope, detail, session, ts, row))
        if severity == SEV_EXCLUDE and row is not None and row not in excluded_rows:
            excluded_rows[row] = code

    parsed: list[tuple[RawRecord, datetime]] = []
    prev_ts: datetime | None = None
    non_monotonic = 0
    for r in records:
        ts = parse_ist(r.raw_timestamp)
        if ts is None:
            add("INVALID_TIMESTAMP", SEV_EXCLUDE, "RECORD", f"Unparseable timestamp {r.raw_timestamp!r}", row=r.row_no)
            continue
        if prev_ts is not None and ts < prev_ts:
            non_monotonic += 1
            add("NON_MONOTONIC_TIMESTAMP", SEV_WARN, "RECORD", f"{ts.isoformat()} follows {prev_ts.isoformat()}",
                ts=ts.isoformat(), row=r.row_no)
        prev_ts = ts
        parsed.append((r, ts))

    by_ts: dict[datetime, list[RawRecord]] = defaultdict(list)
    for r, ts in parsed:
        by_ts[ts].append(r)
    for ts, rows in by_ts.items():
        if len(rows) < 2:
            continue
        values = {(x.open_raw, x.high_raw, x.low_raw, x.close_raw, x.volume_raw) for x in rows}
        if len(values) == 1:
            for x in rows[1:]:
                add("DUPLICATE_TIMESTAMP_IDENTICAL", SEV_EXCLUDE, "RECORD",
                    f"Identical duplicate of row {rows[0].row_no}", ts=ts.isoformat(), row=x.row_no)
        else:
            for x in rows:
                add("DUPLICATE_TIMESTAMP_CONFLICTING", SEV_EXCLUDE, "RECORD",
                    f"{len(rows)} rows with differing values share this timestamp; none can be chosen",
                    ts=ts.isoformat(), row=x.row_no)

    valid: list[tuple[RawRecord, Candle]] = []
    volume_values: list[Decimal | None] = []
    for r, ts in parsed:
        if r.row_no in excluded_rows:
            continue
        o, h, lo, c = (_dec(r.open_raw), _dec(r.high_raw), _dec(r.low_raw), _dec(r.close_raw))
        if None in (o, h, lo, c):
            add("MISSING_OHLC_VALUE", SEV_EXCLUDE, "RECORD", "One or more OHLC values missing or non-numeric",
                ts=ts.isoformat(), row=r.row_no)
            continue
        if min(o, h, lo, c) <= 0 or h < max(o, c) or lo > min(o, c) or h < lo:
            add("INVALID_OHLC_RELATIONSHIP", SEV_EXCLUDE, "RECORD", f"O={o} H={h} L={lo} C={c}",
                ts=ts.isoformat(), row=r.row_no)
            continue
        session = calendar.get_session(ts.date())
        if not session.is_trading_day:
            add("UNEXPECTED_TRADING_DATE", SEV_EXCLUDE, "RECORD", f"{ts.date()} is {session.session_type}",
                session=ts.date().isoformat(), ts=ts.isoformat(), row=r.row_no)
            continue
        expected = set(session.expected_bar_times(timeframe)) if timeframe in ("1m", "5m") else set()
        if expected and ts not in expected:
            add("UNEXPECTED_TIMESTAMP", SEV_EXCLUDE, "RECORD",
                f"{ts.strftime('%H:%M')} is not an expected {timeframe} bar-open time for this session",
                session=ts.date().isoformat(), ts=ts.isoformat(), row=r.row_no)
            continue
        vol = _dec(r.volume_raw) if r.volume_raw is not None else None
        if r.volume_raw is not None and str(r.volume_raw).strip() and (vol is None or vol < 0):
            add("INVALID_VOLUME", SEV_WARN, "RECORD", f"Volume {r.volume_raw!r}", ts=ts.isoformat(), row=r.row_no)
            vol = None
        volume_values.append(vol)
        valid.append((r, Candle(ts, float(o), float(h), float(lo), float(c), None if vol is None else float(vol))))

    valid.sort(key=lambda x: x[1].timestamp)
    candles = [c for _, c in valid]

    # Volume: zero stays zero and is never treated as traded volume.
    present = [v for v in volume_values if v is not None]
    volume_all_zero = bool(present) and all(v == 0 for v in present)
    if not present:
        add("VOLUME_MISSING", SEV_INFO, "DATASET", "No usable volume values; volume analytics unavailable")
    elif volume_all_zero:
        add("VOLUME_ALL_ZERO", SEV_WARN, "DATASET",
            f"All {len(present)} volume values are zero; zero is not genuine traded volume")
    elif any(v == 0 for v in present):
        add("ZERO_VOLUME_RECORDS", SEV_WARN, "DATASET", f"{sum(1 for v in present if v == 0)} records have zero volume")

    # Outliers (flagged, not excluded): range or close-to-close move far beyond the dataset's typical size.
    if len(candles) > 20:
        ranges = [(c.high - c.low) / c.close for c in candles]
        rets = [abs(candles[i].close / candles[i - 1].close - 1) for i in range(1, len(candles))]
        med_r = median(ranges) or 1e-12
        med_ret = median(rets) or 1e-12
        for i, c in enumerate(candles):
            ret = rets[i - 1] if i else 0.0
            if ranges[i] > OUTLIER_RANGE_MULTIPLE * med_r or ret > OUTLIER_RETURN_MULTIPLE * med_ret:
                add("OUTLIER_CANDLE", SEV_WARN, "RECORD",
                    f"range {ranges[i]:.5f} (median {med_r:.5f}); |return| {ret:.5f} (median {med_ret:.5f})",
                    session=c.session_date.isoformat(), ts=c.timestamp.isoformat())

    # Sessions: compare present bars with the calendar's expected bar-open times.
    sessions: dict[date, list[Candle]] = defaultdict(list)
    for c in candles:
        sessions[c.session_date].append(c)
    unverified = 0
    for d in sorted(sessions):
        s = calendar.get_session(d)
        if not s.is_verified:
            unverified += 1
        expected = list(s.expected_bar_times(timeframe)) if timeframe in ("1m", "5m") else []
        got = {c.timestamp for c in sessions[d]}
        missing = [t for t in expected if t not in got]
        key = d.isoformat()
        if s.session_type not in ("REGULAR", "UNKNOWN"):
            add("SPECIAL_SESSION", SEV_EXCLUDE, "SESSION", f"{s.session_type} session ({len(expected)} expected bars)",
                session=key)
            excluded_sessions.setdefault(key, "SPECIAL_SESSION")
        if not missing:
            continue
        first_present = min(got)
        last_present = max(got)
        internal = [t for t in missing if first_present < t < last_present]
        leading = [t for t in missing if t < first_present]
        trailing = [t for t in missing if t > last_present]
        if internal:
            add("MISSING_INTERVALS", SEV_EXCLUDE, "SESSION",
                f"{len(internal)} missing bar(s) inside the session, first {internal[0].strftime('%H:%M')}", session=key)
            excluded_sessions.setdefault(key, "MISSING_INTERVALS")
        if trailing:
            add("SHORT_SESSION", SEV_EXCLUDE, "SESSION",
                f"Ends at {last_present.strftime('%H:%M')}; {len(trailing)} expected bar(s) absent at close", session=key)
            excluded_sessions.setdefault(key, "SHORT_SESSION")
        if leading:
            add("PARTIAL_SESSION", SEV_EXCLUDE, "SESSION",
                f"Starts at {first_present.strftime('%H:%M')}; {len(leading)} expected bar(s) absent at open", session=key)
            excluded_sessions.setdefault(key, "PARTIAL_SESSION")
    if unverified:
        add("CALENDAR_UNVERIFIED_DATES", SEV_INFO, "DATASET",
            f"{unverified} session date(s) fall outside verified NSE calendar ranges; default schedule assumed")
    if sessions:
        first_d, last_d = min(sessions), max(sessions)
        for d, label in ((first_d, "first"), (last_d, "last")):
            if d.isoformat() in excluded_sessions:
                add("DATASET_BOUNDARY_INCOMPLETE", SEV_WARN, "DATASET",
                    f"The {label} session ({d}) is incomplete: {excluded_sessions[d.isoformat()]}", session=d.isoformat())

    clean = tuple(c for c in candles if c.session_date.isoformat() not in excluded_sessions)
    clean_sessions = len({c.session_date for c in clean})
    counts = Counter(f.code for f in findings)

    limitations = []
    if info.partition == PARTITION_SYNTHETIC:
        limitations.append("SYNTHETIC_TEST_FIXTURE: engineering verification only; not market data")
    if volume_all_zero or not present:
        limitations.append("Volume unusable: no volume indicators, VWAP or volume participation may be computed")
    if non_monotonic:
        limitations.append(f"{non_monotonic} record(s) out of chronological order in the source; analysis uses sorted order")
    limitations.append("Exclusions are recorded, never repaired, interpolated or filled")

    purposes: dict[str, str] = {}
    enough = clean_sessions >= MIN_CLEAN_SESSIONS_FOR_RESEARCH
    for p in ALL_PURPOSES:
        if p == PURPOSE_VOLUME_VWAP:
            purposes[p] = "REJECTED: volume all zero or missing" if (volume_all_zero or not present) else "SUPPORTED"
        elif p in (PURPOSE_PRICE_STRUCTURE, PURPOSE_TREND_REGIME, PURPOSE_VOLATILITY, PURPOSE_HYPOTHESIS_TESTING):
            if not enough:
                purposes[p] = f"REJECTED: {clean_sessions} clean sessions (< {MIN_CLEAN_SESSIONS_FOR_RESEARCH})"
            elif info.partition == PARTITION_SYNTHETIC:
                purposes[p] = "ENGINEERING_VERIFICATION_ONLY (synthetic fixture)"
            else:
                purposes[p] = "SUPPORTED_WITH_EXCLUSIONS" if excluded_sessions or excluded_rows else "SUPPORTED"

    detail = tuple(findings[:_DETAIL_CAP])
    body = {
        "dataset_id": info.dataset_id, "content_hash": info.content_hash, "engine": ENGINE_VERSION,
        "findings": [asdict(f) for f in findings], "excluded_rows": sorted(excluded_rows.items()),
        "excluded_sessions": sorted(excluded_sessions.items()), "purposes": purposes, "limitations": limitations,
    }
    report_hash = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    report = QualityReport(
        dataset_id=info.dataset_id, dataset_name=info.name, version=info.version, source_id=info.source_id,
        partition=info.partition, permission_status=info.permission_status, content_hash=info.content_hash,
        first_timestamp=candles[0].timestamp.isoformat() if candles else None,
        last_timestamp=candles[-1].timestamp.isoformat() if candles else None,
        record_count=len(records), valid_record_count=len(candles), session_count=len(sessions),
        clean_session_count=clean_sessions, finding_counts=dict(sorted(counts.items())), findings=detail,
        excluded_rows=dict(sorted(excluded_rows.items())), excluded_sessions=dict(sorted(excluded_sessions.items())),
        limitations=tuple(limitations), purposes=purposes, report_hash=report_hash,
    )
    return QualityAssessment(report, clean, tuple(candles))
