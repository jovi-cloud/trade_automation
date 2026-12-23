"""Deterministic data-quality checks for QORVEX M2.5.

Checks never repair data. Missing observations are counted, never filled; an
unknown expected schedule yields NOT_APPLICABLE / None, never a zero.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from .adapters import TIMEFRAME_DELTAS
from .models import (
    CALENDAR_CONTINUOUS,
    CALENDAR_MONTHLY,
    CALENDAR_NONE,
    CALENDAR_NSE_SESSIONS,
    CHECK_FAIL,
    CHECK_NOT_APPLICABLE,
    CHECK_PASS,
    CHECK_WARN,
    OHLC_FAMILIES,
    PROV_SYNTHETIC_TEST_FIXTURE,
    REQUIRED_FIELDS,
    DatasetObservation,
    DatasetSpec,
    PermissionDecision,
    QualityCheck,
    QualityReport,
    RejectedRecord,
    parse_utc,
    to_utc_iso,
    worst_check_status,
)


VOLUME_MAX_ZERO_RATIO = Decimal("0.05")
VOLUME_SPIKE_MULTIPLE = Decimal("50")
SPACING_GAP_MULTIPLE = 3

DEFAULT_STALE_AFTER_SECONDS = {
    "1m": 4 * 86400.0,
    "5m": 4 * 86400.0,
    "15m": 4 * 86400.0,
    "30m": 4 * 86400.0,
    "1h": 4 * 86400.0,
    "1d": 7 * 86400.0,
    "1mo": 75 * 86400.0,
}


@dataclass(frozen=True)
class BuildStats:
    extracted: int
    rejected: tuple[RejectedRecord, ...]
    out_of_range: int
    future_excluded: int
    not_yet_available: int
    unknown_availability: int
    exact_duplicates: int
    conflicting_keys: tuple[tuple[str, str], ...]
    utc_offsets: tuple[str, ...]
    out_of_order: int


@dataclass(frozen=True)
class ExpectedSchedule:
    """Expected observation keys for one series. `key_kind` is TIMESTAMP, DATE or MONTH."""

    key_kind: str
    expected: tuple[str, ...]
    per_session_expected: dict[str, int] = field(default_factory=dict)
    unverified_dates: tuple[str, ...] = ()


@dataclass(frozen=True)
class CoverageSummary:
    expected: int | None
    observed_expected: int
    missing: int | None
    unexpected: int


def _rejections(stats: BuildStats, prefix: str) -> list[RejectedRecord]:
    return [r for r in stats.rejected if r.reason.startswith(prefix)]


def expected_schedule(spec: DatasetSpec, calendar: Any | None) -> ExpectedSchedule | None:
    start, end = parse_utc(spec.start), parse_utc(spec.end)
    if spec.calendar_policy == CALENDAR_NONE:
        return None
    if spec.calendar_policy == CALENDAR_CONTINUOUS:
        step = TIMEFRAME_DELTAS.get(spec.timeframe)
        if step is None:
            return None
        keys, cursor = [], start
        while cursor < end:
            keys.append(to_utc_iso(cursor))
            cursor += step
        return ExpectedSchedule("TIMESTAMP", tuple(keys))
    if spec.calendar_policy == CALENDAR_MONTHLY:
        keys, y, m = [], start.year, start.month
        while datetime(y, m, 1, tzinfo=start.tzinfo) < end:
            keys.append(f"{y:04d}-{m:02d}")
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return ExpectedSchedule("MONTH", tuple(keys))
    if spec.calendar_policy == CALENDAR_NSE_SESSIONS:
        if calendar is None:
            return None
        tz = ZoneInfo(spec.timezone)
        local_start, local_end = start.astimezone(tz), end.astimezone(tz)
        day, last = local_start.date(), local_end.date()
        keys: list[str] = []
        per_session: dict[str, int] = {}
        unverified: list[str] = []
        while day <= last:
            session = calendar.get_session(day)
            if session.is_trading_day:
                if spec.timeframe == "1d":
                    if datetime(day.year, day.month, day.day, tzinfo=tz) < local_end:
                        keys.append(day.isoformat())
                        per_session[day.isoformat()] = 1
                elif spec.timeframe in ("1m", "5m"):
                    bars = [t for t in session.expected_bar_times(timeframe=spec.timeframe) if local_start <= t < local_end]
                    if bars:
                        per_session[day.isoformat()] = len(bars)
                        keys.extend(to_utc_iso(t) for t in bars)
                else:
                    return None
                if day.isoformat() in per_session and not session.is_verified:
                    unverified.append(day.isoformat())
            day += timedelta(days=1)
        kind = "DATE" if spec.timeframe == "1d" else "TIMESTAMP"
        return ExpectedSchedule(kind, tuple(keys), per_session, tuple(unverified))
    return None


def _obs_key(obs: DatasetObservation, kind: str, tz: ZoneInfo) -> str:
    ts = parse_utc(obs.observation_timestamp)
    if kind == "DATE":
        return ts.astimezone(tz).date().isoformat()
    if kind == "MONTH":
        return f"{ts.year:04d}-{ts.month:02d}"
    return obs.observation_timestamp


def _check(check_id: str, category: str, status: str, detail: str, **metrics: Any) -> QualityCheck:
    return QualityCheck(check_id, category, status, metrics, detail)


def run_quality_checks(
    *,
    spec: DatasetSpec,
    family: str,
    observations: Sequence[DatasetObservation],
    stats: BuildStats,
    permission: PermissionDecision,
    research_permission: PermissionDecision,
    source_registered: bool,
    transformations: Sequence[str],
    calendar: Any | None,
) -> tuple[QualityReport, CoverageSummary]:
    checks: list[QualityCheck] = []
    required = REQUIRED_FIELDS.get(family, ())
    tz = ZoneInfo(spec.timezone)
    as_of = to_utc_iso(spec.as_of)

    # -------------------------------------------------------------- structural
    missing_required = sum(1 for o in observations for f in required if o.get(f) is None)
    checks.append(_check(
        "STRUCT_REQUIRED_FIELDS", "STRUCTURAL", CHECK_FAIL if missing_required else CHECK_PASS,
        f"required fields {list(required)} missing or null in {missing_required} value(s)",
        required_fields=list(required), missing_required_values=missing_required,
    ))
    bad_values = _rejections(stats, "INVALID_VALUE")
    checks.append(_check(
        "STRUCT_DATA_TYPES", "STRUCTURAL", CHECK_FAIL if bad_values else CHECK_PASS,
        f"{len(bad_values)} record(s) rejected for non-numeric or non-finite values",
        rejected=len(bad_values), references=[r.reference for r in bad_values[:50]],
    ))
    nulls = Counter(k for o in observations for k, v in o.values if v is None and k not in required)
    checks.append(_check(
        "STRUCT_NULL_VALUES", "STRUCTURAL", CHECK_WARN if nulls else CHECK_PASS,
        "null optional values are kept as unavailable, never zero", null_counts=dict(sorted(nulls.items())),
    ))
    dup_status = CHECK_FAIL if stats.conflicting_keys else (CHECK_WARN if stats.exact_duplicates else CHECK_PASS)
    checks.append(_check(
        "STRUCT_DUPLICATES", "STRUCTURAL", dup_status,
        "exact duplicates collapsed; conflicting duplicate keys excluded from the dataset",
        exact_duplicates_collapsed=stats.exact_duplicates,
        conflicting_keys_excluded=len(stats.conflicting_keys),
        conflicting_keys=[list(k) for k in stats.conflicting_keys[:50]],
    ))
    keys = [o.key for o in observations]
    checks.append(_check(
        "STRUCT_UNIQUE_KEYS", "STRUCTURAL", CHECK_PASS if len(keys) == len(set(keys)) else CHECK_FAIL,
        "(series_id, observation_timestamp) is unique", rows=len(keys), unique_keys=len(set(keys)),
    ))
    bad_ts = _rejections(stats, "INVALID_TIMESTAMP")
    checks.append(_check(
        "STRUCT_INVALID_TIMESTAMPS", "STRUCTURAL", CHECK_FAIL if bad_ts else CHECK_PASS,
        f"{len(bad_ts)} record(s) rejected for unparsable timestamps",
        rejected=len(bad_ts), references=[r.reference for r in bad_ts[:50]],
    ))

    # -------------------------------------------------------------- temporal
    checks.append(_check(
        "TEMP_MONOTONIC_SOURCE_ORDER", "TEMPORAL", CHECK_WARN if stats.out_of_order else CHECK_PASS,
        "source rows out of chronological order (dataset is re-sorted deterministically)",
        out_of_order=stats.out_of_order,
    ))
    checks.append(_check(
        "TEMP_TIMEZONE_CONSISTENCY", "TEMPORAL", CHECK_WARN if len(stats.utc_offsets) > 1 else CHECK_PASS,
        "UTC offsets observed in source timestamps; all stored timestamps are canonical UTC",
        utc_offsets=list(stats.utc_offsets), declared_timezone=spec.timezone,
    ))
    late = sum(1 for o in observations if o.observation_timestamp > as_of)
    checks.append(_check(
        "TEMP_FUTURE_OBSERVATIONS", "TEMPORAL", CHECK_FAIL if late else CHECK_PASS,
        "observations after as_of are excluded before the dataset is formed",
        excluded_after_as_of=stats.future_excluded, remaining_after_as_of=late,
    ))
    checks.append(_check(
        "TEMP_AS_OF_AVAILABILITY", "TEMPORAL", CHECK_WARN if stats.unknown_availability else CHECK_PASS,
        "observations not yet available, or with unknown availability, at as_of are excluded",
        excluded_not_yet_available=stats.not_yet_available,
        excluded_unknown_availability=stats.unknown_availability,
    ))

    schedule = expected_schedule(spec, calendar)
    expected_total: int | None = None
    observed_expected = 0
    unexpected_total = 0
    missing_ranges = 0
    missing_sessions: list[str] = []
    partial_sessions: list[str] = []
    gap_sessions: list[str] = []
    short_sessions: list[str] = []
    by_series: dict[str, list[DatasetObservation]] = defaultdict(list)
    for o in observations:
        by_series[o.series_id].append(o)

    if schedule is not None:
        expected_set = set(schedule.expected)
        expected_total = len(schedule.expected) * len(spec.series_ids)
        for series_id in sorted(spec.series_ids):
            observed = {_obs_key(o, schedule.key_kind, tz) for o in by_series.get(series_id, [])}
            observed_expected += len(observed & expected_set)
            unexpected_total += len(observed - expected_set)
            in_run = False
            for k in schedule.expected:
                if k not in observed:
                    if not in_run:
                        missing_ranges += 1
                    in_run = True
                else:
                    in_run = False
            if schedule.key_kind == "TIMESTAMP" and schedule.per_session_expected:
                obs_by_day: dict[str, set[str]] = defaultdict(set)
                for k in observed & expected_set:
                    obs_by_day[parse_utc(k).astimezone(tz).date().isoformat()].add(k)
                exp_by_day: dict[str, list[str]] = defaultdict(list)
                for k in schedule.expected:
                    exp_by_day[parse_utc(k).astimezone(tz).date().isoformat()].append(k)
                for day, exp_keys in sorted(exp_by_day.items()):
                    present = obs_by_day.get(day, set())
                    if not present:
                        missing_sessions.append(f"{series_id}:{day}")
                    elif len(present) < len(exp_keys):
                        partial_sessions.append(f"{series_id}:{day}")
                        flags = [k in present for k in exp_keys]
                        first, last = flags.index(True), len(flags) - 1 - flags[::-1].index(True)
                        if not all(flags[first:last + 1]):
                            gap_sessions.append(f"{series_id}:{day}")
                        else:
                            short_sessions.append(f"{series_id}:{day}")
            elif schedule.key_kind in ("DATE", "MONTH"):
                missing_sessions.extend(f"{series_id}:{k}" for k in schedule.expected if k not in observed)

    missing_total = None if expected_total is None else expected_total - observed_expected
    checks.append(_check(
        "TEMP_MISSING_INTERVALS", "TEMPORAL",
        CHECK_NOT_APPLICABLE if schedule is None else (CHECK_WARN if missing_total else CHECK_PASS),
        "expected observations absent from the source (never filled)" if schedule else
        "no expected schedule for this calendar policy; missing intervals cannot be determined",
        missing_observations=missing_total, missing_ranges=missing_ranges if schedule else None,
    ))

    spacing_gaps = 0
    if schedule is None:
        for series_obs in by_series.values():
            stamps = [parse_utc(o.observation_timestamp) for o in series_obs]
            diffs = [(b - a).total_seconds() for a, b in zip(stamps, stamps[1:])]
            if len(diffs) >= 3:
                med = median(diffs)
                spacing_gaps += sum(1 for d in diffs if med > 0 and d > SPACING_GAP_MULTIPLE * med)
    gap_count = len(gap_sessions) + spacing_gaps
    checks.append(_check(
        "TEMP_UNEXPECTED_GAPS", "TEMPORAL", CHECK_WARN if gap_count else CHECK_PASS,
        "interior gaps inside otherwise observed sessions, or spacing gaps > "
        f"{SPACING_GAP_MULTIPLE}x median when no schedule exists",
        gap_sessions=gap_sessions, spacing_gaps=spacing_gaps,
    ))

    if spec.calendar_policy == CALENDAR_NSE_SESSIONS:
        if schedule is None:
            status, detail = CHECK_WARN, "calendar unavailable or timeframe unsupported for session alignment"
        else:
            status = CHECK_WARN if (unexpected_total or schedule.unverified_dates) else CHECK_PASS
            detail = "observations outside expected NSE session slots, and dates outside verified calendar ranges"
        checks.append(_check(
            "TEMP_SESSION_ALIGNMENT", "TEMPORAL", status, detail,
            outside_expected_slots=unexpected_total,
            unverified_calendar_dates=list(schedule.unverified_dates) if schedule else None,
        ))
    else:
        checks.append(_check(
            "TEMP_SESSION_ALIGNMENT", "TEMPORAL", CHECK_NOT_APPLICABLE,
            f"calendar policy {spec.calendar_policy} has no exchange sessions", outside_expected_slots=None,
        ))

    # -------------------------------------------------------------- OHLC
    ohlc_rows = [o for o in observations if all(o.get(f) is not None for f in ("open", "high", "low", "close"))]
    if family in OHLC_FAMILIES or ohlc_rows:
        violations = 0
        for o in ohlc_rows:
            op, hi, lo, cl = o.get("open"), o.get("high"), o.get("low"), o.get("close")
            if not (hi >= op and hi >= cl and lo <= op and lo <= cl and hi >= lo):
                violations += 1
        checks.append(_check(
            "OHLC_RELATIONSHIPS", "OHLC", CHECK_FAIL if violations else CHECK_PASS,
            "high >= open, close, low and low <= open, close", rows_checked=len(ohlc_rows), violations=violations,
        ))
    else:
        checks.append(_check("OHLC_RELATIONSHIPS", "OHLC", CHECK_NOT_APPLICABLE, "no OHLC fields", violations=None))
    price_fields = ("open", "high", "low", "close")
    negative = sum(1 for o in observations for f in price_fields if (v := o.get(f)) is not None and v < 0)
    zero = sum(1 for o in observations for f in price_fields if (v := o.get(f)) is not None and v == 0)
    if any(o.has_field(f) for o in observations for f in price_fields):
        checks.append(_check(
            "OHLC_NON_NEGATIVE_PRICES", "OHLC",
            CHECK_FAIL if negative else (CHECK_WARN if zero else CHECK_PASS),
            "prices must not be negative; zero prices are suspicious", negative_values=negative, zero_values=zero,
        ))
    else:
        checks.append(_check("OHLC_NON_NEGATIVE_PRICES", "OHLC", CHECK_NOT_APPLICABLE, "no price fields"))

    # -------------------------------------------------------------- volume
    if family in OHLC_FAMILIES or any(o.has_field("volume") for o in observations):
        vols = [o.get("volume") for o in observations]
        present = [v for v in vols if v is not None]
        missing_v = len(vols) - len(present)
        zero_v = sum(1 for v in present if v == 0)
        negative_v = sum(1 for v in present if v < 0)
        nonzero = [v for v in present if v > 0]
        spikes = 0
        constant = False
        if nonzero:
            med = median(nonzero)
            spikes = sum(1 for v in nonzero if med > 0 and v > VOLUME_SPIKE_MULTIPLE * med)
            constant = len(nonzero) > 2 and len(set(nonzero)) == 1
        total = len(vols)
        usable = (
            total > 0 and missing_v == 0 and negative_v == 0 and bool(nonzero)
            and Decimal(zero_v) / Decimal(total) <= VOLUME_MAX_ZERO_RATIO and not constant
        )
        status = CHECK_FAIL if negative_v else (CHECK_PASS if usable and not spikes else CHECK_WARN)
        checks.append(_check(
            "VOLUME_INTEGRITY", "VOLUME", status,
            "volume missing, zero, negative or suspicious; unusable volume blocks volume/VWAP certification",
            rows=total, missing=missing_v, zero=zero_v, negative=negative_v,
            all_zero=bool(present) and zero_v == len(present), constant_nonzero=constant,
            spikes_over_50x_median=spikes, volume_usable=usable,
        ))
    else:
        checks.append(_check("VOLUME_INTEGRITY", "VOLUME", CHECK_NOT_APPLICABLE, "family has no volume",
                             volume_usable=False))

    # -------------------------------------------------------------- provenance
    wrong_source = sum(1 for o in observations if o.source_id != spec.source_id)
    checks.append(_check(
        "PROV_SOURCE_IDENTIFIED", "PROVENANCE",
        CHECK_PASS if source_registered and not wrong_source else CHECK_FAIL,
        "every observation identifies the registered dataset source",
        source_id=spec.source_id, registered=source_registered, mismatched_rows=wrong_source,
    ))
    checks.append(_check(
        "PROV_PERMISSION", "PROVENANCE",
        CHECK_FAIL if not permission.allowed else (CHECK_PASS if research_permission.allowed else CHECK_WARN),
        "build uses authorised; research use evaluated separately",
        permission_status=permission.permission_status,
        build_uses=list(permission.uses),
        research_use_allowed=research_permission.allowed,
        research_denied_uses=list(research_permission.denied_uses),
        evidence_reference=permission.evidence_reference,
    ))
    unrevisioned = sum(1 for o in observations if not o.source_revision or o.source_revision == "UNREVISIONED")
    checks.append(_check(
        "PROV_REVISION_INFO", "PROVENANCE", CHECK_WARN if unrevisioned else CHECK_PASS,
        "rows without upstream revision identifiers cannot prove later source changes",
        unrevisioned_rows=unrevisioned,
    ))
    provenance_counts = Counter(o.provenance for o in observations)
    mixed = PROV_SYNTHETIC_TEST_FIXTURE in provenance_counts and len(provenance_counts) > 1
    checks.append(_check(
        "PROV_CLASSIFICATION", "PROVENANCE", CHECK_FAIL if mixed else CHECK_PASS,
        "synthetic and genuine observations must never be combined",
        provenance_counts=dict(sorted(provenance_counts.items())),
    ))
    flags = Counter(o.source_quality_flag for o in observations)
    non_valid = {k: v for k, v in flags.items() if k != "VALID"}
    checks.append(_check(
        "PROV_SOURCE_QUALITY_FLAGS", "PROVENANCE", CHECK_WARN if non_valid else CHECK_PASS,
        "source-specific quality flags are preserved per observation", flag_counts=dict(sorted(flags.items())),
    ))
    upstream_rejects = [r for r in stats.rejected if r.reason.startswith(("UPSTREAM_PERMISSION", "UNKNOWN_"))]
    checks.append(_check(
        "PROV_UPSTREAM_REJECTIONS", "PROVENANCE", CHECK_WARN if upstream_rejects else CHECK_PASS,
        "rows refused by upstream permission or classification rules",
        rejected=len(upstream_rejects), reasons=dict(Counter(r.reason for r in upstream_rejects)),
    ))
    checks.append(_check(
        "PROV_LINEAGE", "PROVENANCE", CHECK_PASS if transformations else CHECK_FAIL,
        "every transformation from extraction to final dataset is recorded", steps=len(transformations),
    ))

    # -------------------------------------------------------------- coverage
    coverage_pct = None
    if expected_total:
        coverage_pct = str((Decimal(observed_expected) / Decimal(expected_total) * 100).quantize(Decimal("0.0001")))
    if not observations:
        cov_status = CHECK_FAIL
    elif schedule is None:
        cov_status = CHECK_NOT_APPLICABLE
    else:
        cov_status = CHECK_PASS if missing_total == 0 and not missing_sessions else CHECK_WARN
    checks.append(_check(
        "COVERAGE_COMPLETENESS", "COVERAGE", cov_status,
        "expected vs observed observations; unknown schedules report None, never zero",
        rows=len(observations), expected=expected_total, observed_expected=observed_expected if schedule else None,
        missing=missing_total, unexpected=unexpected_total if schedule else None, coverage_pct=coverage_pct,
        missing_sessions=missing_sessions, partial_sessions=partial_sessions, short_sessions=short_sessions,
        gap_sessions=gap_sessions,
    ))
    stale_after = spec.stale_after_seconds
    if stale_after is None:
        stale_after = DEFAULT_STALE_AFTER_SECONDS.get("1mo" if spec.calendar_policy == CALENDAR_MONTHLY else spec.timeframe)
    if stale_after is None or not observations:
        checks.append(_check("COVERAGE_FRESHNESS", "COVERAGE", CHECK_NOT_APPLICABLE, "no freshness threshold or no data"))
    else:
        reference = min(parse_utc(spec.as_of), parse_utc(spec.end))
        stale_series = []
        for series_id in sorted(spec.series_ids):
            series_obs = by_series.get(series_id)
            last = parse_utc(series_obs[-1].observation_timestamp) if series_obs else None
            if last is None or (reference - last).total_seconds() > stale_after:
                stale_series.append(series_id)
        checks.append(_check(
            "COVERAGE_FRESHNESS", "COVERAGE", CHECK_WARN if stale_series else CHECK_PASS,
            f"latest observation older than {stale_after:.0f}s before min(as_of, end)",
            stale_series=stale_series, stale_after_seconds=stale_after,
        ))

    report = QualityReport(worst_check_status([c.status for c in checks]), tuple(checks))
    return report, CoverageSummary(expected_total, observed_expected, missing_total, unexpected_total)
