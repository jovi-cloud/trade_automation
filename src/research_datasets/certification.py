"""Purpose-specific dataset suitability certification for QORVEX M2.5.

`technical_status` is what the data itself supports for the purpose. `status` then
applies provenance and permission: synthetic data is always SYNTHETIC_ONLY and a
source without research-use permission is PERMISSION_BLOCKED, while the technical
finding is preserved alongside so neither silently overrides the other.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Mapping

from .models import (
    CERT_CERTIFIED,
    CERT_CERTIFIED_WITH_LIMITATIONS,
    CERT_INSUFFICIENT_DATA,
    CERT_PERMISSION_BLOCKED,
    CERT_REJECTED,
    CERT_SYNTHETIC_ONLY,
    CERT_UNKNOWN,
    CHECK_FAIL,
    CHECK_NOT_APPLICABLE,
    CHECK_PASS,
    CHECK_WARN,
    FAMILY_BREADTH_PRICES,
    FAMILY_MACRO_VALUE,
    FAMILY_OHLC,
    FAMILY_SECTOR_OHLC,
    FAMILY_VOLATILITY_VALUE,
    PARTITION_SYNTHETIC,
    PURPOSE_BREADTH,
    PURPOSE_HISTORICAL_QUANT,
    PURPOSE_MACRO,
    PURPOSE_PRICE_STRUCTURE,
    PURPOSE_REALISED_VOLATILITY,
    PURPOSE_SECTOR_RELATIVE_STRENGTH,
    PURPOSE_TREND_REGIME,
    PURPOSE_VOLUME_VWAP,
    DatasetManifest,
    DatasetValidationError,
    PermissionDecision,
    PurposeRequirements,
    QualityReport,
    SuitabilityAssessment,
    parse_utc,
)


_PRICE = frozenset({FAMILY_OHLC, FAMILY_SECTOR_OHLC})

DEFAULT_REQUIREMENTS: Mapping[str, PurposeRequirements] = {
    PURPOSE_PRICE_STRUCTURE: PurposeRequirements(_PRICE, 100, Decimal("90"), 1),
    PURPOSE_TREND_REGIME: PurposeRequirements(_PRICE, 200, Decimal("90"), 30),
    PURPOSE_REALISED_VOLATILITY: PurposeRequirements(_PRICE | {FAMILY_VOLATILITY_VALUE}, 30, Decimal("90"), 20),
    PURPOSE_VOLUME_VWAP: PurposeRequirements(_PRICE, 100, Decimal("90"), 1, requires_volume=True),
    PURPOSE_BREADTH: PurposeRequirements(frozenset({FAMILY_BREADTH_PRICES}), 20, Decimal("80"), 1, min_series=5),
    PURPOSE_MACRO: PurposeRequirements(frozenset({FAMILY_MACRO_VALUE}), 12, Decimal("90"), 180),
    PURPOSE_SECTOR_RELATIVE_STRENGTH: PurposeRequirements(frozenset({FAMILY_SECTOR_OHLC}), 60, Decimal("90"), 30,
                                                          min_series=2),
    PURPOSE_HISTORICAL_QUANT: PurposeRequirements(_PRICE, 1000, Decimal("95"), 365),
}

# Checks whose FAIL/WARN matter for every purpose. Permission is evaluated separately.
_GENERAL_CHECKS = (
    "STRUCT_REQUIRED_FIELDS", "STRUCT_DATA_TYPES", "STRUCT_NULL_VALUES", "STRUCT_DUPLICATES", "STRUCT_UNIQUE_KEYS",
    "STRUCT_INVALID_TIMESTAMPS", "TEMP_MONOTONIC_SOURCE_ORDER", "TEMP_TIMEZONE_CONSISTENCY",
    "TEMP_FUTURE_OBSERVATIONS", "TEMP_AS_OF_AVAILABILITY", "TEMP_MISSING_INTERVALS", "TEMP_UNEXPECTED_GAPS",
    "TEMP_SESSION_ALIGNMENT", "PROV_SOURCE_IDENTIFIED", "PROV_REVISION_INFO", "PROV_CLASSIFICATION",
    "PROV_SOURCE_QUALITY_FLAGS", "PROV_UPSTREAM_REJECTIONS", "PROV_LINEAGE", "COVERAGE_COMPLETENESS",
    "COVERAGE_FRESHNESS",
)
_PRICE_CHECKS = ("OHLC_RELATIONSHIPS", "OHLC_NON_NEGATIVE_PRICES")


def assess_suitability(
    *,
    purpose: str,
    manifest: DatasetManifest | None,
    quality: QualityReport | None,
    research_permission: PermissionDecision | None,
    requirements: Mapping[str, PurposeRequirements] | None = None,
) -> SuitabilityAssessment:
    reqs_map = dict(DEFAULT_REQUIREMENTS)
    reqs_map.update(requirements or {})
    if purpose not in reqs_map:
        raise DatasetValidationError(f"Unknown research purpose: {purpose!r}")
    if manifest is None or quality is None or research_permission is None:
        return SuitabilityAssessment(
            build_id=manifest.build_id if manifest else "", purpose=purpose, status=CERT_UNKNOWN,
            technical_status=CERT_UNKNOWN, permission_status="UNKNOWN", passed_checks=(), failed_checks=(),
            reasons=("NO_QUALITY_REPORT_OR_PERMISSION_EVIDENCE",), limitations=(),
        )
    reqs = reqs_map[purpose]

    relevant = list(_GENERAL_CHECKS)
    if manifest.family in _PRICE or manifest.family == FAMILY_BREADTH_PRICES:
        relevant += list(_PRICE_CHECKS)
    if reqs.requires_volume:
        relevant.append("VOLUME_INTEGRITY")
    checks = [c for c in quality.checks if c.check_id in relevant]
    passed = tuple(c.check_id for c in checks if c.status == CHECK_PASS)
    failed = tuple(c.check_id for c in checks if c.status == CHECK_FAIL)
    warned = [c for c in checks if c.status == CHECK_WARN]

    reasons: list[str] = []
    limitations: list[str] = []
    exclusions: list[str] = []
    coverage = quality.check("COVERAGE_COMPLETENESS")
    volume = quality.check("VOLUME_INTEGRITY")

    def technical() -> str:
        if manifest.family not in reqs.families:
            reasons.append(f"FAMILY_{manifest.family}_NOT_APPLICABLE_TO_{purpose}")
            return CERT_REJECTED
        if manifest.row_count == 0:
            reasons.append("EMPTY_DATASET")
            return CERT_INSUFFICIENT_DATA
        hard = [f for f in failed if f != "COVERAGE_COMPLETENESS"]
        if hard:
            reasons.extend(f"FAILED_{f}" for f in hard)
            return CERT_REJECTED
        if reqs.requires_volume and (volume is None or not volume.metrics.get("volume_usable")):
            m = dict(volume.metrics) if volume else {}
            reasons.append(
                f"VOLUME_UNUSABLE(missing={m.get('missing')}, zero={m.get('zero')}, negative={m.get('negative')}, "
                f"all_zero={m.get('all_zero')})"
            )
            return CERT_REJECTED
        if len(manifest.series_ids) < reqs.min_series:
            reasons.append(f"SERIES_{len(manifest.series_ids)}_BELOW_{reqs.min_series}")
            return CERT_INSUFFICIENT_DATA
        if manifest.row_count < reqs.min_observations:
            reasons.append(f"ROWS_{manifest.row_count}_BELOW_{reqs.min_observations}")
            return CERT_INSUFFICIENT_DATA
        span_days = _span_days(manifest)
        if span_days is not None and span_days < reqs.min_span_days:
            reasons.append(f"SPAN_{span_days:.2f}D_BELOW_{reqs.min_span_days}D")
            return CERT_INSUFFICIENT_DATA
        pct = coverage.metrics.get("coverage_pct") if coverage else None
        if pct is not None and Decimal(pct) < reqs.min_coverage_pct:
            reasons.append(f"COVERAGE_{pct}_BELOW_{reqs.min_coverage_pct}")
            return CERT_INSUFFICIENT_DATA
        if coverage is None or coverage.status == CHECK_NOT_APPLICABLE:
            limitations.append("COVERAGE_UNDETERMINED_NO_EXPECTED_SCHEDULE")
        for c in warned:
            limitations.append(f"{c.check_id}: {c.detail}")
        if not reqs.requires_volume and volume is not None and volume.status != CHECK_NOT_APPLICABLE \
                and not volume.metrics.get("volume_usable"):
            limitations.append("VOLUME_UNUSABLE: volume-derived features must not be used")
        if coverage is not None:
            exclusions.extend(f"GAP_SESSION:{s}" for s in coverage.metrics.get("gap_sessions", []))
            exclusions.extend(f"PARTIAL_SESSION:{s}" for s in coverage.metrics.get("short_sessions", []))
        alignment = quality.check("TEMP_SESSION_ALIGNMENT")
        if alignment is not None:
            exclusions.extend(f"UNVERIFIED_CALENDAR_DATE:{d}" for d in alignment.metrics.get("unverified_calendar_dates") or [])
        return CERT_CERTIFIED_WITH_LIMITATIONS if (limitations or exclusions) else CERT_CERTIFIED

    technical_status = technical()
    if manifest.data_partition == PARTITION_SYNTHETIC:
        status = CERT_SYNTHETIC_ONLY
        reasons.append("SYNTHETIC_TEST_FIXTURE_NOT_ELIGIBLE_FOR_GENUINE_CERTIFICATION")
    elif not research_permission.allowed:
        status = CERT_PERMISSION_BLOCKED
        reasons.append(f"RESEARCH_PERMISSION_DENIED({research_permission.permission_status}: {research_permission.reason})")
    else:
        status = technical_status

    return SuitabilityAssessment(
        build_id=manifest.build_id,
        purpose=purpose,
        status=status,
        technical_status=technical_status,
        permission_status=research_permission.permission_status,
        passed_checks=passed,
        failed_checks=failed,
        reasons=tuple(reasons),
        limitations=tuple(limitations),
        recommended_exclusions=tuple(exclusions),
    )


def _span_days(manifest: DatasetManifest) -> float | None:
    if not manifest.first_observation or not manifest.last_observation:
        return None
    return (parse_utc(manifest.last_observation) - parse_utc(manifest.first_observation)).total_seconds() / 86400.0
